"use strict";
// Card duel in the card window (#1404 option 3, "A oder B?"): two cards side by side with roles,
// mana value, source-deck frequency n/N and the observed fit with the rest of the deck against
// the group's baseline. An observation, never "better". Rendered from app.js (openCard).

function duelPct(value) { return value === null || value === undefined ? "unknown" : StudioUI.pct(value, 1); }

function duelTable(h, data, deps) {
  const a = data.a, b = data.b;
  const freq = (side) => side.decks === null ? `unknown / ${StudioUI.num(side.of, 0)}` : `${StudioUI.num(side.decks, 0)} / ${StudioUI.num(side.of, 0)} (${duelPct(side.share)})`;
  const fit = (side) => side.fit === null ? "unknown (no source deck plays this card)" : `${duelPct(side.fit)} in ${StudioUI.num(side.fit_decks, 0)} decks` + (side.small ? " · small group" : "");
  const roles = (side) => side.roles.length ? side.roles.map(deps.roleName).join(", ") : "no known role";
  const row = (label, left, right) => h("tr", {}, h("th", { scope: "row" }, label), h("td", {}, left), h("td", {}, right));
  return h("div", { class: "table-wrap" }, h("table", { id: "duel-table" },
    h("thead", {}, h("tr", {}, h("th", {}, ""), h("th", {}, a.name), h("th", {}, b.name))),
    h("tbody", {},
      row("In the deck", a.in_deck ? "yes" : "no", b.in_deck ? "yes" : "no"),
      row("Type", deps.groupName(a.group), deps.groupName(b.group)),
      row("Mana value", a.mana_value === null ? "unknown" : StudioUI.numFlex(a.mana_value, 2), b.mana_value === null ? "unknown" : StudioUI.numFlex(b.mana_value, 2)),
      row("Roles", roles(a), roles(b)),
      row("Usage in source decks", freq(a), freq(b)),
      row("Fit with your other cards", fit(a), fit(b)))));
}

function renderDuelBox(into, card, deps) {
  const { h } = deps;
  const candidates = deps.pool().filter((other) => other.card_id !== card.card_id && !other.basic);
  const listId = "duel-list";
  const input = h("input", { type: "search", list: listId, placeholder: "Card to compare", "aria-label": "Card for comparison" });
  const runBtn = h("button", { type: "button", id: "duel-run" }, "Compare");
  const out = h("div", { id: "duel-result" });
  let request = 0; // only the newest comparison may fill the box
  const run = async () => {
    const mine = ++request;
    const other = candidates.find((entry) => entry.name === input.value);
    if (!other) { out.replaceChildren(h("p", { class: "muted" }, "Choose a card from the pool.")); return; }
    const busy = typeof StudioUI !== "undefined" && StudioUI.createBusyView
      ? StudioUI.createBusyView({
          title: `Comparing ${card.name} and ${other.name} …`,
          stages: [
            { afterSec: 0, text: "Comparing source decks and shared roles …" },
            { afterSec: 3, text: "Checking fit with your other cards …" },
          ],
          lines: 2,
          compact: true,
        })
      : null;
    if (typeof StudioUI !== "undefined" && StudioUI.setControlsBusy) {
      StudioUI.setControlsBusy([input, runBtn], true);
    }
    out.replaceChildren(busy ? busy.el : h("p", { class: "muted" }, "Comparing …"));
    try {
      const data = await deps.api("/api/card-duel", "POST", { commander: deps.commander, deck_card_ids: deps.deckCardIds(), card_a: card.card_id, card_b: other.card_id, cohort: deps.cohort() });
      if (mine !== request) return;
      out.replaceChildren(
        duelTable(h, data, deps),
        h("p", { class: "note" }, `Baseline: an average of ${duelPct(data.baseline)} deiner ${StudioUI.num(data.other_cards, 0)} of your other cards per source deck in “${deps.cohortLabel()}” (${StudioUI.num(data.cohort.decks, 0)} decks${data.cohort.small ? ", small group" : ""}).` + (data.shared_roles.length ? ` Shared roles: ${data.shared_roles.map(deps.roleName).join(", ")}.` : " No shared roles.")),
        h("p", { class: "note" }, "These are observations, not a judgment of which card is better. Fit is the average share of your other cards (excluding the two compared cards, commanders, and basic lands) played in source decks containing the card. The baseline uses all source decks in the group."));
    } catch (error) {
      if (mine !== request) return;
      out.replaceChildren(h("p", { class: "warn" }, "Could not compare these cards."));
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
    h("h3", {}, "Card comparison"),
    h("datalist", { id: listId }, candidates.slice(0, 1500).map((entry) => h("option", { value: entry.name }))),
    h("div", { class: "actions" }, input, runBtn),
    out);
}
