"use strict";

const cardduelGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
const duelPercent = (...args) => {
  const render = () => StudioUI.pct(...args);
  return StudioUI.withWorkspacePresentation ? StudioUI.withWorkspacePresentation(render) : render();
};
const duelNumFlex = (...args) => {
  const render = () => StudioUI.numFlex(...args);
  return StudioUI.withWorkspacePresentation ? StudioUI.withWorkspacePresentation(render) : render();
};
const duelNum = (...args) => {
  const render = () => StudioUI.num(...args);
  return StudioUI.withWorkspacePresentation ? StudioUI.withWorkspacePresentation(render) : render();
};
// Card duel in the card window (#1404 option 3, "A oder B?"): two cards side by side with roles,
// mana value, source-deck frequency n/N and the observed fit with the rest of the deck against
// the group's baseline. An observation, never "better". Rendered from app.js (openCard).

function duelPct(value) { return value === null || value === undefined ? (cardduelGerman ? "unbekannt" : "unknown") : duelPercent(value, 1); }

function duelTable(h, data, deps) {
  const a = data.a, b = data.b;
  const freq = (side) => !side.of ? (cardduelGerman ? "unbekannt (keine Quelldecks)" : "unknown (no source decks)") : side.decks === null ? (cardduelGerman ? `unbekannt / ${duelNum(side.of, 0)}` : `unknown / ${duelNum(side.of, 0)}`) : `${duelNum(side.decks, 0)} / ${duelNum(side.of, 0)} (${duelPct(side.share)})`;
  const fit = (side) => side.fit === null ? (cardduelGerman ? "unbekannt" : "unknown") : (cardduelGerman ? `${duelPct(side.fit)} in ${duelNum(side.fit_decks, 0)} Decks` : `${duelPct(side.fit)} in ${duelNum(side.fit_decks, 0)} decks`) + (side.small ? (cardduelGerman ? " · kleine Gruppe" : " · small group") : "");
  const roles = (side) => side.roles.length ? side.roles.map(deps.roleName).join(", ") : (cardduelGerman ? "keine Rolle bekannt" : "no known role");
  const row = (label, left, right) => h("tr", {}, h("th", { scope: "row" }, label), h("td", {}, left), h("td", {}, right));
  return h("div", { class: "table-wrap" }, h("table", { id: "duel-table" },
    h("thead", {}, h("tr", {}, h("th", {}, ""), h("th", {}, a.name), h("th", {}, b.name))),
    h("tbody", {},
      row((cardduelGerman ? "Im Deck" : "In the deck"), a.in_deck ? (cardduelGerman ? "ja" : "yes") : (cardduelGerman ? "nein" : "no"), b.in_deck ? (cardduelGerman ? "ja" : "yes") : (cardduelGerman ? "nein" : "no")),
      row((cardduelGerman ? "Typ" : "Type"), deps.groupName(a.group), deps.groupName(b.group)),
      row((cardduelGerman ? "Manawert" : "Mana value"), a.mana_value === null ? (cardduelGerman ? "unbekannt" : "unknown") : duelNumFlex(a.mana_value, 2), b.mana_value === null ? (cardduelGerman ? "unbekannt" : "unknown") : duelNumFlex(b.mana_value, 2)),
      row((cardduelGerman ? "Rollen" : "Roles"), roles(a), roles(b)),
      row((cardduelGerman ? "Spielen sie (Quelldecks)" : "Usage in source decks"), freq(a), freq(b)),
      row((cardduelGerman ? "Passung zu deinen übrigen Karten" : "Fit with your other cards"), fit(a), fit(b)))));
}

function renderDuelBox(into, card, deps) {
  const { h } = deps;
  const candidates = deps.pool().filter((other) => other.card_id !== card.card_id && !other.basic);
  const listId = "duel-list";
  const input = h("input", { type: "search", list: listId, placeholder: (cardduelGerman ? "Karte zum Vergleich" : "Card to compare"), "aria-label": (cardduelGerman ? "Karte für das Karten-Duell" : "Card for comparison") });
  const runBtn = h("button", { type: "button", id: "duel-run" }, (cardduelGerman ? "Vergleichen" : "Compare"));
  const out = h("div", { id: "duel-result" });
  let request = 0; // only the newest comparison may fill the box
  const run = async () => {
    const mine = ++request;
    const other = candidates.find((entry) => entry.name === input.value);
    if (!other) { out.replaceChildren(h("p", { class: "muted" }, (cardduelGerman ? "Bitte eine Karte aus dem Pool wählen." : "Choose a card from the pool."))); return; }
    const busy = typeof StudioUI !== "undefined" && StudioUI.createBusyView
      ? StudioUI.createBusyView({
          title: (cardduelGerman ? `Karten-Duell (${card.name} vs. ${other.name}) wird berechnet …` : `Comparing ${card.name} and ${other.name} …`),
          stages: [
            { afterSec: 0, text: (cardduelGerman ? "Quelldecks und gemeinsame Rollen werden verglichen …" : "Comparing source decks and shared roles …") },
            { afterSec: 3, text: (cardduelGerman ? "Passung zu deinen übrigen Karten wird ausgewertet …" : "Checking fit with your other cards …") },
          ],
          lines: 2,
          compact: true,
        })
      : null;
    if (typeof StudioUI !== "undefined" && StudioUI.setControlsBusy) {
      StudioUI.setControlsBusy([input, runBtn], true);
    }
    out.replaceChildren(busy ? busy.el : h("p", { class: "muted" }, (cardduelGerman ? "Wird verglichen …" : "Comparing …")));
    try {
      const data = await deps.api("/api/card-duel", "POST", { commander: deps.commander, deck_card_ids: deps.deckCardIds(), card_a: card.card_id, card_b: other.card_id, cohort: deps.cohort() });
      if (mine !== request) return;
      out.replaceChildren(
        duelTable(h, data, deps),
        h("p", { class: "note" }, (cardduelGerman ? `Grundwert: Ø ${duelPct(data.baseline)} deiner ${duelNum(data.other_cards, 0)} übrigen Karten je Quelldeck in „${deps.cohortLabel()}“ (${duelNum(data.cohort.decks, 0)} Decks${data.cohort.small ? ", kleine Gruppe" : ""}).` : `Baseline: an average of ${duelPct(data.baseline)} of ${duelNum(data.other_cards, 0)} other cards per source deck in “${deps.cohortLabel()}” (${duelNum(data.cohort.decks, 0)} decks${data.cohort.small ? ", small group" : ""}).`) + (data.shared_roles.length ? (cardduelGerman ? ` Gemeinsame Rollen: ${data.shared_roles.map(deps.roleName).join(", ")}.` : ` Shared roles: ${data.shared_roles.map(deps.roleName).join(", ")}.`) : (cardduelGerman ? " Keine gemeinsame Rolle." : " No shared roles."))),
        h("p", { class: "note" }, "These are observations, not a judgment of which card is better. Fit is the average share of your other cards (excluding the two compared cards, commanders, and basic lands) played in source decks containing the card. The baseline uses all source decks in the group."));
    } catch (error) {
      if (mine !== request) return;
      out.replaceChildren(h("p", { class: "warn" }, (cardduelGerman ? "Das Duell konnte nicht berechnet werden." : "Could not compare these cards.")));
      deps.fail(error);
    } finally {
      if (busy) busy.stop();
      if (typeof StudioUI !== "undefined" && StudioUI.setControlsBusy) {
        StudioUI.setControlsBusy([input, runBtn], false);
      }
    }
  };
  runBtn.addEventListener("click", run);
  into.replaceChildren(
    h("h3", {}, (cardduelGerman ? "Karten-Duell" : "Card comparison")),
    h("datalist", { id: listId }, candidates.slice(0, 1500).map((entry) => h("option", { value: entry.name }))),
    h("div", { class: "actions" }, input, runBtn),
    out);
}
