"use strict";

const buildlistGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
// Build list by storage location (#1404): the deck's cards grouped by where they lie, to put
// a deck together physically. Facts only: counts with their origin, unknown stays "Location
// unknown", never 0; no rating; marks are not read. The tick boxes live only in
// this browser (localStorage, per deck state). Opened from the export dialog by app.js.

const BUILD_LIST_NF = { format: (value) => StudioUI.num(value, 0) };

function buildListDigest(entries) {
  // An unsaved draft has no revision: its ticks are keyed by the list itself, so two drafts never share them.
  const text = entries.map((e) => `${e.card_id}:${e.zone}:${e.quantity}`).sort().join("|");
  let hash = 5381;
  for (let i = 0; i < text.length; i += 1) hash = ((hash * 33) ^ text.charCodeAt(i)) >>> 0;
  return hash.toString(16);
}
function buildListKey(deps) {
  const revision = deps.state.baseRevision && !deps.state.dirty ? deps.state.baseRevision : `entwurf-${buildListDigest(deps.entries())}`;
  return `buildlist:${deps.state.deckId || "entwurf"}:${revision}`;
}
function buildListTickId(group, item) {
  return `${group.location_id === null ? "unknown" : group.location_id}:${item.card_id}`;
}
function buildListLoadTicks(key) {
  try { return new Set(JSON.parse(localStorage.getItem(key) || "[]")); } catch (error) { return new Set(); }
}
function buildListSaveTicks(key, ticks) {
  try { localStorage.setItem(key, JSON.stringify([...ticks])); } catch (error) { /* only a convenience */ }
}

function buildListAmount(item) {
  const part = item.needed !== item.quantity ? (buildlistGerman ? `${BUILD_LIST_NF.format(item.quantity)} von ${BUILD_LIST_NF.format(item.needed)}×` : `${BUILD_LIST_NF.format(item.quantity)} of ${BUILD_LIST_NF.format(item.needed)}×`) : `${BUILD_LIST_NF.format(item.quantity)}×`;
  if (item.exact === false) return (buildlistGerman ? `${part} (Bestand mindestens${item.unknown_lots ? `, + ${BUILD_LIST_NF.format(item.unknown_lots)} Posten ohne Anzahl` : ""})` : `${part} (minimum quantity${item.unknown_lots ? `, + ${BUILD_LIST_NF.format(item.unknown_lots)} lots without counts` : ""})`);
  return part;
}

const BUILD_LIST_ORIGIN = (buildlistGerman ? "Standorte aus der Sammlungsdatei (02_PHYSICAL_LOTS und 03_LOCATIONS), je Karte und Standort summiert. Mengen mit nicht vollständig gezählten Posten sind als Mindestwerte markiert." : "Locations from the collection file (02_PHYSICAL_LOTS and 03_LOCATIONS), summed per card and location. Counts with a lower-bound lot are marked as minimums.");

function buildListNote(note) {
  // Translate the generated allocation wrapper, never the saved deck names it contains.
  return note && !buildlistGerman ? note.replace(/^in (.*) gebunden \((\d+)\)$/, "Allocated to $1 ($2)") : note || "";
}

function buildListError(data) {
  return buildlistGerman ? `Summenprüfung fehlgeschlagen: ${BUILD_LIST_NF.format(data.totals.counted)} Karten in der Bauliste, ${BUILD_LIST_NF.format(data.totals.list_size)} in der Deckliste.` : `Count check failed: ${BUILD_LIST_NF.format(data.totals.counted)} cards in the build list, ${BUILD_LIST_NF.format(data.totals.list_size)} in the deck list.`;
}

function buildListGroupTitle(data, group) {
  const name = group.location_id === null ? (buildlistGerman ? "Standort unbekannt" : "Location unknown") : group.name;
  return `${name} (${BUILD_LIST_NF.format(group.count)} ${buildlistGerman ? (group.count === 1 ? "Karte" : "Karten") : (group.count === 1 ? "card" : "cards")})`;
}

function buildListText(data, deckName) {
  const lines = [(buildlistGerman ? `Bauliste ${deckName} (${BUILD_LIST_NF.format(data.totals.list_size)} Karten)` : `Build list: ${deckName} (${BUILD_LIST_NF.format(data.totals.list_size)} cards)`), ""];
  if (data.commander.length) {
    lines.push(`Commander (${BUILD_LIST_NF.format(data.commander.length)})`);
    for (const item of data.commander) lines.push(`1 ${item.name}` + (item.placements.length ? ` – ${item.placements.map((p) => p.name).join(", ")}` : (buildlistGerman ? " – Standort unbekannt" : " – Location unknown")) + (item.note ? ` – ${buildListNote(item.note)}` : ""));
    lines.push("");
  }
  for (const group of data.groups) {
    lines.push(`${buildListGroupTitle(data, group)}`);
    for (const item of group.cards) lines.push(`${BUILD_LIST_NF.format(item.quantity)} ${item.name}` + (item.exact === false ? (buildlistGerman ? " (Bestand mindestens)" : " (minimum quantity)") : "") + (item.note ? ` – ${buildListNote(item.note)}` : ""));
    lines.push("");
  }
  if (data.basic_lands.cards.length) {
    lines.push((buildlistGerman ? `Standardländer (${BUILD_LIST_NF.format(data.basic_lands.count)} Karten)` : `Basic lands (${BUILD_LIST_NF.format(data.basic_lands.count)} cards)`));
    for (const item of data.basic_lands.cards) lines.push(`${BUILD_LIST_NF.format(item.quantity)} ${item.name}`);
    lines.push("");
  }
  lines.push((buildlistGerman ? `Summe ${BUILD_LIST_NF.format(data.totals.counted)} von ${BUILD_LIST_NF.format(data.totals.list_size)} Karten` : `Total: ${BUILD_LIST_NF.format(data.totals.counted)} of ${BUILD_LIST_NF.format(data.totals.list_size)} cards`));
  if (data.error) lines.push(buildListError(data));
  return lines.join("\n") + "\n";
}

function buildListTable(h, data, group, ticks, onTick) {
  const rows = group.cards.map((item) => {
    const id = `bl-${group.location_id || "unknown"}-${item.card_id}`;
    const box = h("input", { type: "checkbox", id, checked: ticks.has(buildListTickId(group, item)), "aria-label": (buildlistGerman ? `${item.name} eingesteckt` : `${item.name} packed`), onchange: (event) => onTick(buildListTickId(group, item), event.target.checked) });
    return h("tr", {}, h("td", { class: "tick" }, box), h("td", { class: "num" }, buildListAmount(item)), h("td", {}, h("label", { for: id }, item.name)),
      h("td", { class: "note" }, buildListNote(item.note)));
  });
  return h("div", { class: "table-wrap" }, h("table", { class: "bl-table" }, h("tbody", {}, rows)));
}

function buildListPrint() {
  // The print rules apply only while this class is set, so printing any other view stays untouched.
  const done = () => document.body.classList.remove("printing-buildlist");
  document.body.classList.add("printing-buildlist");
  window.addEventListener("afterprint", done, { once: true });
  try { window.print(); } finally { done(); }
}

// deps: { h, api, state, entries, closeModal, toast, fail }
async function showBuildList(deps) {
  const { h, $ } = { h: deps.h, $: (id) => document.getElementById(id) };
  const box = $("modal-box");
  box.className = "plain wide buildlist";
  const heading = h("h2", {}, (buildlistGerman ? "Bauliste nach Standort" : "Build list by location")); // gone once another window took the box
  box.replaceChildren(heading, h("p", { class: "muted" }, (buildlistGerman ? "Wird berechnet …" : "Preparing build list …")));
  $("modal").hidden = false;
  let data;
  try {
    data = await deps.api("/api/build-list", "POST", { cards: deps.entries(), owned_only: true, deck_id: deps.state.deckId || null });
  } catch (error) {
    if (!heading.isConnected || $("modal").hidden) return;
    box.replaceChildren(h("h2", {}, (buildlistGerman ? "Bauliste nach Standort" : "Build list by location")), h("p", { class: "warn" }, (buildlistGerman ? "Die Bauliste konnte nicht berechnet werden." : "Could not prepare the build list.")), h("div", { class: "actions" }, h("button", { type: "button", onclick: deps.closeModal }, (buildlistGerman ? "Schließen" : "Close"))));
    deps.fail(error);
    return;
  }
  if (!heading.isConnected || $("modal").hidden) return;
  const key = buildListKey(deps);
  const ticks = buildListLoadTicks(key);
  const deck = deps.state.decks.find((item) => item.deck_id === deps.state.deckId);
  const deckName = (deck && deck.name) || deps.state.deckId || (buildlistGerman ? "Entwurf" : "Draft");
  const onTick = (cardId, on) => { if (on) ticks.add(cardId); else ticks.delete(cardId); buildListSaveTicks(key, ticks); };
  const status = data.card_status;
  const copyText = h("textarea", { id: "buildlist-copy-text", readonly: true, hidden: true, "aria-label": (buildlistGerman ? "Bauliste als Text" : "Build list as text") });
  const copy = h("button", { type: "button", id: "buildlist-copy", onclick: async () => {
    const text = buildListText(data, deckName);
    copyText.value = text;
    try { await navigator.clipboard.writeText(text); copyText.hidden = true; deps.toast((buildlistGerman ? "Bauliste als Text kopiert." : "Build list copied as text.")); } catch (error) {
      copyText.hidden = false; copyText.select(); deps.toast((buildlistGerman ? "Kopieren nicht erlaubt: der Text steht unten zum Markieren." : "Could not copy. Select the text below to copy it manually."), "error");
    }
  } }, (buildlistGerman ? "Als Text kopieren" : "Copy as text"));
  const nodes = [
    h("h2", {}, (buildlistGerman ? `Bauliste nach Standort – ${deckName}` : `Build list by location – ${deckName}`)),
    h("p", { id: "buildlist-summary", class: "note" },
      (buildlistGerman ? `${BUILD_LIST_NF.format(status.of)} Nichtland-Karten (ohne Commander und Standardländer): ${BUILD_LIST_NF.format(status.exact)} mit vollständig exaktem Standort, ${BUILD_LIST_NF.format(status.lower_bound)} nur mit „mindestens“-Bestand, ${BUILD_LIST_NF.format(status.partly_unknown)} teils und ${BUILD_LIST_NF.format(status.unknown)} ganz ohne bekannten Standort. ` : `${BUILD_LIST_NF.format(status.of)} cards (excluding the commander and basic lands): ${BUILD_LIST_NF.format(status.exact)} fully located with exact counts, ${BUILD_LIST_NF.format(status.lower_bound)} located only with minimum counts, ${BUILD_LIST_NF.format(status.partly_unknown)} partly located, and ${BUILD_LIST_NF.format(status.unknown)} with no known location. `), BUILD_LIST_ORIGIN),
    data.error ? h("p", { id: "buildlist-error", class: "warn" }, buildListError(data)) : "",
    h("div", { class: "actions no-print" }, copy, h("button", { type: "button", id: "buildlist-print", onclick: buildListPrint }, (buildlistGerman ? "Drucken" : "Print")), h("button", { type: "button", onclick: deps.closeModal }, (buildlistGerman ? "Schließen" : "Close"))),
    copyText,
  ];
  if (data.commander.length) {
    nodes.push(h("h3", {}, `Commander (${BUILD_LIST_NF.format(data.commander.length)})`), h("ul", { class: "bl-commander" }, data.commander.map((item) =>
      h("li", {}, item.name, " – ", item.placements.length ? item.placements.map((p) => (buildlistGerman ? `${p.name}${p.exact ? "" : " (mindestens)"}` : `${p.name}${p.exact ? "" : " (at least)"}`)).join(", ") : (buildlistGerman ? "Standort unbekannt" : "Location unknown"), item.unknown && item.placements.length ? (buildlistGerman ? `, ${BUILD_LIST_NF.format(item.unknown)} von ${BUILD_LIST_NF.format(item.needed)} Standort unbekannt` : `, ${BUILD_LIST_NF.format(item.unknown)} of ${BUILD_LIST_NF.format(item.needed)} locations unknown`) : "", item.note ? ` – ${buildListNote(item.note)}` : ""))));
  }
  for (const group of data.groups) {
    const unknown = group.location_id === null;
    nodes.push(h("h3", { class: unknown ? "bl-unknown" : "" }, buildListGroupTitle(data, group)), buildListTable(h, data, group, ticks, onTick));
    if (unknown) nodes.push(h("p", { class: "note" }, (buildlistGerman ? "Für diese Exemplare nennt die Sammlungsdatei keinen Standort (oder nur „Unbekannt / nicht direkt belegt“)." : "The collection file lists no verified location for these copies.")));
  }
  if (data.basic_lands.cards.length) {
    nodes.push(h("h3", {}, (buildlistGerman ? `Standardländer (${BUILD_LIST_NF.format(data.basic_lands.count)} Karten)` : `Basic lands (${BUILD_LIST_NF.format(data.basic_lands.count)} cards)`)), h("p", { class: "note" }, (buildlistGerman ? "Ohne Standortzwang." : "No location required.")),
      h("div", { class: "table-wrap" }, h("table", { class: "bl-table" }, h("tbody", {}, data.basic_lands.cards.map((item) => h("tr", {}, h("td", { class: "num" }, `${BUILD_LIST_NF.format(item.quantity)}×`), h("td", {}, item.name)))))));
  }
  nodes.push(h("p", { id: "buildlist-total", class: data.error ? "warn" : "note" }, (buildlistGerman ? `Summe: ${BUILD_LIST_NF.format(data.totals.counted)} von ${BUILD_LIST_NF.format(data.totals.list_size)} Karten (Commander ${BUILD_LIST_NF.format(data.totals.commander)}, Standorte ${BUILD_LIST_NF.format(data.totals.in_groups)}, Standardländer ${BUILD_LIST_NF.format(data.totals.basic_lands)}).` : `Total: ${BUILD_LIST_NF.format(data.totals.counted)} of ${BUILD_LIST_NF.format(data.totals.list_size)} cards (commander: ${BUILD_LIST_NF.format(data.totals.commander)}, locations: ${BUILD_LIST_NF.format(data.totals.in_groups)}, basic lands: ${BUILD_LIST_NF.format(data.totals.basic_lands)}).`)));
  box.replaceChildren(...nodes);
}
if (typeof module !== "undefined") module.exports = { buildListDigest, buildListKey, buildListTickId };
