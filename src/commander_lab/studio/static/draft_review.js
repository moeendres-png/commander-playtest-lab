"use strict";
// BUILD only: a read-only comparison with the revision under the editor. It
// never fetches a different revision or changes the draft to match the server.
const StudioDraftReview = (() => {
  function count(rows) {
    if (!Array.isArray(rows)) return null;
    const main = new Map(), commanders = new Set();
    let total = 0;
    for (const row of rows) {
      if (!row || typeof row.card_id !== "string" || !row.card_id.trim()
          || !Number.isSafeInteger(row.quantity) || row.quantity <= 0) return null;
      if (row.zone === "main" && !main.has(row.card_id)) main.set(row.card_id, row.quantity);
      else if (row.zone === "commander" && row.quantity === 1 && !commanders.has(row.card_id)) commanders.add(row.card_id);
      else return null;
      total += row.quantity;
    }
    return commanders.size && Number.isSafeInteger(total) ? {main, commanders, total} : null;
  }

  function compare(state, rows) {
    const source = state.reviewBase;
    if (!source?.revision || !state.branch || !state.deckId || source.revision !== state.baseRevision || source.deckId !== state.deckId
        || source.branch !== state.branch || state.draftConflict || state.baseStale) return null;
    const saved = count(source.cards), draft = count(rows);
    if (!saved || !draft || saved.commanders.size !== draft.commanders.size
        || [...saved.commanders].some(id => !draft.commanders.has(id))) return null;
    const changes = [];
    let added = 0, removed = 0;
    for (const id of new Set([...saved.main.keys(), ...draft.main.keys()])) {
      const from = saved.main.get(id) || 0, to = draft.main.get(id) || 0;
      if (from === to) continue;
      changes.push({id, from, to});
      if (to > from) added += to - from;
      else removed += from - to;
    }
    return {before:saved.total, after:draft.total, added, removed, changes};
  }

  function bind(state, revision, cards) {
    state.reviewBase = {deckId:state.deckId, branch:state.branch, revision, cards};
  }

  function render({h, state, entries, copy, num, openCard, blocked, goToView}) {
    const button = document.getElementById("draft-review-open");
    if (!button || typeof HTMLDialogElement === "undefined" || !HTMLDialogElement.prototype.showModal) return;
    const list = entries();
    const diff = blocked ? null : compare(state, list);
    // Invalidate an open review when another tab, variant or revision has
    // replaced the editor. A draft PUT alone leaves the list unchanged.
    const stamp = diff && JSON.stringify([state.deckId, state.branch, state.baseRevision, list]);
    const old = document.getElementById("draft-review");
    if (old && old.reviewStamp !== stamp) { old.close(); old.remove(); }
    button.hidden = false;
    button.disabled = !diff;
    const title = copy("Review draft", "Entwurf prüfen");
    const fmt = n => num(n, 0);
    button.textContent = diff?.changes.length ? title + "   +" + fmt(diff.added) + "  −" + fmt(diff.removed) : title;
    button.onclick = !diff ? null : () => {
      const existing = document.getElementById("draft-review");
      if (existing?.open) return;
      existing?.remove();
      const dialog = h("dialog", {id:"draft-review", "aria-labelledby":"draft-review-title"});
      dialog.reviewStamp = stamp;
      const owned = StudioWishlist.summarizeDeckOwnership(list, state.byId);
      const section = (positive, label, amount) => {
        const rows = diff.changes.filter(item => (item.to > item.from) === positive);
        return h("section", {class:positive ? "dr-plus" : "dr-minus"},
          h("h3", {}, label, h("span", {}, (positive ? "+" : "−") + fmt(amount))),
          rows.length ? h("ul", {}, rows.map(({id, from, to}) => {
            const card = state.byId.get(id);
            const name = card?.name || copy("Card not in the current pool", "Karte nicht im aktuellen Pool");
            const label = card?.name ? h("button", {type:"button", onclick:() => {
              dialog.close();
              openCard(card);
            }}, name) : h("span", {}, name);
            return h("li", {}, label, h("strong", {}, fmt(from) + " → " + fmt(to)));
          })) : h("p", {class:"muted"}, copy("No changes", "Keine Änderungen")));
      };
      const path = diff.after > 100 ? "cut" : diff.after < 100 ? "pool" : "check";
      const next = path === "cut" ? copy("Review cuts", "Kürzen prüfen")
        : path === "pool" ? copy("Find cards", "Karten finden") : copy("Check deck", "Deck prüfen");
      const deck = state.decks.find(d => d.deck_id === state.deckId);
      const stat = (name, value) => h("div", {}, name, h("strong", {}, value));
      dialog.append(
        h("header", {},
          h("div", {}, h("span", {class:"muted"}, deck?.name || state.deckId, " · ", state.branch),
            h("h2", {id:"draft-review-title"}, title)),
          h("button", {type:"button", onclick:() => dialog.close()}, copy("Close", "Schließen"))),
        h("p", {}, copy("Loaded revision → current editor. Counts include the commander.",
          "Geladener Stand → aktueller Entwurf. Die Zahlen enthalten den Commander.")),
        h("div", {class:"dr-stats"},
          stat(copy("Cards", "Karten"), fmt(diff.before) + " → " + fmt(diff.after)),
          stat(copy("Owned", "Im Besitz"), fmt(owned.owned) + "/" + fmt(owned.total)),
          stat(copy("Missing", "Fehlend"), fmt(owned.missing) + "/" + fmt(owned.total)),
          stat(copy("Ownership unknown", "Besitz unbekannt"), fmt(owned.unknown) + "/" + fmt(owned.total))),
        diff.changes.length ? h("div", {class:"dr-columns"},
          section(true, copy("Added", "Hinzugefügt"), diff.added),
          section(false, copy("Removed", "Entfernt"), diff.removed))
          : h("p", {class:"dr-unchanged"}, copy("Same cards and quantities as the loaded revision.",
            "Karten und Mengen entsprechen dem geladenen Stand.")),
        h("footer", {},
          h("span", {class:"muted"}, copy("Review only. No changes are applied.", "Nur zur Prüfung. Es wird nichts geändert.")),
          h("button", {type:"button", class:"primary", onclick:() => {
            dialog.close();
            goToView(path);
          }}, next)));
      dialog.addEventListener("keydown", event => {
        event.stopPropagation();
        if ((event.ctrlKey || event.metaKey) && ["s", "k"].includes(event.key.toLowerCase())) event.preventDefault();
      });
      dialog.addEventListener("close", () => dialog.remove(), {once:true});
      document.body.append(dialog);
      dialog.showModal();
    };
  }
  return {bind, compare, render};
})();
if (typeof module !== "undefined") module.exports = StudioDraftReview;
