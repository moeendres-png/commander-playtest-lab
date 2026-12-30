"use strict";
// BUILD tab "Recommendations" (#2630): researched cards per playstyle from /api/recommendations.
// Proposals only: the order is the one of the stored research, nothing is scored or ranked here.
// DOM creation uses only h(); "Take over" goes through the editor's own remove and add.

const StudioRecommend = (() => {
  const german = () => typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
  const copy = (en, de) => (german() ? de : en);
  const said = (value) => (value ? value[german() ? "de" : "en"] : "");
  const num = (value) => StudioUI.num(value, 0);
  // [key, English, German, shows the card]
  const FILTERS = [
    ["all", "All", "Alle", () => true],
    ["own", "Owned", "Im Besitz", (card) => card.source === "own"],
    ["purchase", "Not owned", "Zukauf", (card) => card.source === "purchase"],
    ["deck", "Already in deck", "Schon im Deck", (card) => card.in_deck],
  ];
  const SECTIONS = [
    ["plan", "Plan", "Plan"],
    ["mulligan", "Mulligan", "Mulligan"],
    ["key_turns", "Key turns", "Wichtige Züge"],
    ["win_conditions", "Win conditions", "Siegwege"],
    ["weaknesses", "Weaknesses", "Schwächen"],
  ];
  const view = { filter: "all", picked: null, answer: null, painted: "", undo: new Map(), cuts: new Map(), busy: false, focus: null, wrap: null, watching: false };

  const requestBody = (deps) => ({ commander: deps.commander, cards: deps.entries(), players: deps.players(), ...deps.cutOrder() });
  const currentKey = (deps) => JSON.stringify([deps.deckKey(), requestBody(deps)]);
  const undoKey = (deps, card) => `${deps.deckKey()}|${card.oracle_id}`;

  // The card that leaves: the person's pick while it is still offered, else the first one.
  const cutOf = (deps, card) => (card.cut_choices || []).find((item) => item.card_id === view.cuts.get(undoKey(deps, card))) || card.cut;

  // A redraw replaces the focused button; the focus returns to its successor unless the person
  // has moved somewhere else in the meantime.
  function watchFocus() {
    if (view.watching || typeof document === "undefined" || !document.addEventListener) return;
    view.watching = true;
    const forget = (event) => { if (view.wrap && !view.wrap.contains(event.target)) view.focus = null; };
    document.addEventListener("focusin", (event) => {
      forget(event);
      if (view.wrap && view.wrap.contains(event.target)) view.focus = event.target.dataset?.focus || null;
    });
    document.addEventListener("pointerdown", forget);
  }
  function restoreFocus(wrap) {
    if (!view.focus || typeof document === "undefined") return;
    if (document.activeElement && document.activeElement !== document.body) return;
    const found = [...wrap.querySelectorAll("[data-focus]")].find((node) => node.dataset.focus === view.focus);
    found?.focus({ preventScroll: true });
  }

  function render(body, deps) {
    const { h, api, fail } = deps;
    watchFocus();
    const token = deps.token();
    const wrap = h("div", { class: "section recommend" });
    body.append(wrap);
    view.wrap = wrap;
    if (view.answer && view.answer.commander !== deps.commander) view.answer = null;
    const key = currentKey(deps);
    if (view.answer) { paint(wrap, deps); restoreFocus(wrap); }
    else wrap.replaceChildren(heading(h), h("p", { class: "muted", role: "status" }, copy("Loading the stored research …", "Gespeicherte Recherche wird geladen …")));
    if (view.answer && view.painted === key) return;
    api("/api/recommendations", "POST", requestBody(deps)).then((data) => {
      if (!deps.isCurrent(token)) return;
      view.answer = { commander: deps.commander, data };
      view.painted = key;
      paint(wrap, deps);
      restoreFocus(wrap);
    }).catch((error) => {
      if (!deps.isCurrent(token)) return;
      view.answer = null;
      wrap.replaceChildren(heading(h), h("p", { class: "muted", role: "alert" }, copy("Could not load recommendations: ", "Empfehlungen nicht lesbar: ") + fail(error, true)));
    });
  }

  const heading = (h) => h("h3", {}, copy("Recommendations ", "Empfehlungen "), h("span", { class: "pill" }, copy("Proposal", "Vorschlag")));

  function sourceLink(h, source, label) {
    const marks = [
      source.status === "snippet_only" ? copy("search excerpt only", "nur Suchausschnitt") : "",
      source.transfer ? copy("transferred from another deck", "aus anderem Deck übertragen") : "",
    ].filter(Boolean);
    return h("span", { class: "recommend-source" },
      /^https?:\/\//.test(source.url)
        ? h("a", { href: source.url, target: "_blank", rel: "noreferrer noopener", title: source.title }, label)
        : label,
      marks.length ? h("span", { class: "muted" }, ` (${marks.join(", ")})`) : null);
  }
  // Named by the site; by the page title where the same list names that site more than once.
  function sourceList(h, data, ids) {
    const found = ids.map((id) => data.sources.find((item) => item.id === id)).filter(Boolean);
    const shared = (item) => found.filter((other) => other.author_or_site === item.author_or_site).length > 1;
    return found.map((item) => sourceLink(h, item, shared(item) ? item.title : item.author_or_site));
  }
  const term = (h, label, ...value) => [h("dt", {}, label), h("dd", {}, ...value)];

  function paint(wrap, deps) {
    const { h } = deps;
    const data = view.answer.data;
    if (!data.stored) {
      wrap.replaceChildren(heading(h), h("p", { class: "muted" }, copy("No research is stored for this commander.", "Für diesen Commander ist keine Recherche gespeichert.")));
      return;
    }
    const remembered = StudioUI.recall(`studio.recommend.playstyle.${deps.commander}`, "");
    const chosen = data.styles.find((item) => item.id === (view.picked || remembered)) || data.styles[0];
    const redraw = () => { paint(wrap, deps); restoreFocus(wrap); };
    const chip = (focus, label, on, pick) => h("button", {
      type: "button", class: "chip" + (on ? " on" : ""), "aria-pressed": String(on), dataset: { focus },
      onclick: () => { view.focus = focus; pick(); redraw(); },
    }, label);
    const shows = FILTERS.find(([key]) => key === view.filter)[3];
    const cards = chosen.recommendations.filter(shows);
    wrap.replaceChildren(...[
      heading(h),
      h("p", { class: "note" }, said(data.note), ` ${copy("Researched", "Recherchiert")}: ${data.observed_on}.`),
      data.rating_unavailable ? h("p", { class: "note" }, copy("Card ratings unavailable.", "Kartenbewertungen nicht verfügbar.")) : null,
      h("div", { class: "chips", role: "group", "aria-label": copy("Playstyle", "Spielweise") },
        data.styles.map((item) => chip(`playstyle:${item.id}`, said(item.title), item === chosen, () => {
          view.picked = item.id;
          StudioUI.remember(`studio.recommend.playstyle.${deps.commander}`, item.id);
        }))),
      h("div", { class: "card-box" },
        h("h4", {}, said(chosen.title)),
        h("dl", { class: "recommend-terms" }, SECTIONS.flatMap(([key, en, de]) => term(h, copy(en, de), said(chosen[key]),
          chosen.inferred.includes(key) ? h("span", { class: "note recommend-inferred" }, copy("Inferred: the research's own reading, not quoted from a source.", "Abgeleitet: Einschätzung der Recherche, kein Zitat aus einer Quelle.")) : null))),
        chosen.sources.length ? h("p", { class: "note" }, copy("Sources: ", "Quellen: "), sourceList(h, data, chosen.sources)) : null),
      h("div", { class: "chips", role: "group", "aria-label": copy("Filter the cards", "Karten filtern") },
        FILTERS.map(([key, en, de, test]) => chip(`filter:${key}`, `${copy(en, de)} (${num(chosen.recommendations.filter(test).length)})`, key === view.filter, () => { view.filter = key; }))),
      h("p", { class: "note" }, copy("Each cut is meant for one swap alone and is recomputed after a takeover.", "Jeder Schnitt gilt für einen Tausch allein und wird nach einer Übernahme neu berechnet.")),
      deps.canTest() && chosen.recommendations.some((card) => taken(deps, card))
        ? h("p", { class: "actions needs-engine" }, h("button", { type: "button", class: "primary small", dataset: { focus: "test" }, onclick: () => deps.saveAndTest() }, copy("Save and test in games", "Speichern und in Spielen testen")),
          h("span", { class: "note" }, copy("Plays the saved revision and your new list with the same seeds against the same opponents.", "Spielt den gespeicherten Stand und deine neue Liste mit gleichen Seeds gegen dieselben Gegner."))) : null,
      cards.length
        ? h("ul", { class: "recommend-list" }, cards.map((card) => row(h, deps, data, card)))
        : h("p", { class: "muted", role: "status" }, copy("No card matches this filter.", "Keine Karte passt zu diesem Filter.")),
      chosen.refused.length ? h("p", { class: "note" }, copy("Not offered (card data): ", "Nicht angeboten (Kartendaten): "),
        chosen.refused.map((item) => `${item.name} (${item.reason === "not_legal" ? copy("not legal in Commander", "in Commander nicht legal") : copy("outside the color identity", "außerhalb der Farbidentität")})`).join(", ")) : null,
      data.disagreements.length ? h("details", {},
        h("summary", { dataset: { focus: "disagreements" } }, copy(`Where the sources disagree (${num(data.disagreements.length)})`, `Wo die Quellen sich widersprechen (${num(data.disagreements.length)})`)),
        h("ul", {}, data.disagreements.map((item) => h("li", {}, said(item), " ", sourceList(h, data, item.sources))))) : null,
      h("details", {},
        h("summary", { dataset: { focus: "sources" } }, copy(`All sources (${num(data.sources.length)})`, `Alle Quellen (${num(data.sources.length)})`)),
        h("ul", {}, data.sources.map((item) => h("li", {}, sourceLink(h, item, `${item.author_or_site}: ${item.title}`),
          h("span", { class: "muted" }, ` · ${item.published || copy("no date", "ohne Datum")} · ${copy("accessed", "abgerufen")} ${item.accessed}`))))),
    ].filter(Boolean));
  }

  // The pool card of a recommendation; a card outside the collection needs the unowned pool.
  async function poolCard(deps, card) {
    let found = card.card_id ? deps.card(card.card_id) : null;
    if (card.source === "purchase" && (!found || !deps.unownedShown())) {
      if (!(await deps.showUnowned())) {
        deps.toast(copy("The card pool changed while loading. Try again.", "Der Kartenpool hat sich beim Laden geändert. Noch einmal versuchen."));
        return null;
      }
      found = deps.card(card.card_id);
    }
    if (!found) deps.toast(copy("This card is not in the card pool with the current pool filters.", "Diese Karte ist mit den aktuellen Pool-Filtern nicht im Kartenpool."));
    return found;
  }

  // What is being edited, read live: deck, variant and card list.
  const edited = (deps) => JSON.stringify([deps.deckKey(), deps.entries()]);

  async function adopt(deps, card) {
    if (view.busy) return;
    if (view.painted !== currentKey(deps)) { deps.toast(copy("Still updating. Try again in a moment.", "Wird noch aktualisiert. Gleich noch einmal versuchen.")); return; }
    view.busy = true;
    const clicked = edited(deps);
    try {
      const into = await poolCard(deps, card);
      if (!into) return;
      if (edited(deps) !== clicked) { // the pool load above takes time; the person may have moved on
        deps.toast(copy("The deck changed while the card was loading; nothing was changed.", "Das Deck hat sich beim Laden der Karte geändert; nichts wurde geändert."));
        return;
      }
      if (deps.qty(into.card_id) >= deps.maxCopies(into)) {
        deps.toast(copy("No free copy, or the card is already in the deck.", "Keine freie Kopie, oder die Karte ist schon im Deck."));
        return;
      }
      const cut = cutOf(deps, card);
      const out = cut && deps.qty(cut.card_id) > 0 ? deps.card(cut.card_id) || { card_id: cut.card_id } : null;
      const key = undoKey(deps, card);
      view.undo.set(key, { added: into, removed: out });
      if (out) deps.remove(out);
      deps.add(into);
      if (!deps.qty(into.card_id)) view.undo.delete(key);
    } finally {
      view.busy = false;
    }
  }

  function undo(deps, card) {
    const key = undoKey(deps, card);
    const record = view.undo.get(key);
    if (!record) return;
    const back = record.removed && !deps.qty(record.removed.card_id) ? deps.card(record.removed.card_id) : null;
    if (record.removed && !deps.qty(record.removed.card_id) && !(back && deps.maxCopies(back) > 0)) {
      deps.toast(copy("The removed card can no longer be put back; nothing was changed.", "Die entfernte Karte lässt sich nicht mehr zurücklegen; nichts wurde geändert."));
      return;
    }
    view.undo.delete(key);
    if (deps.qty(record.added.card_id)) deps.remove(record.added);
    if (back) deps.add(back);
  }

  function ownership(card) {
    if (card.source === "own") return copy(`Owned: ${num(card.owned)}, free: ${num(card.free)}`, `Im Besitz: ${num(card.owned)}, frei: ${num(card.free)}`);
    if (card.source === "purchase") return copy("Not owned", "Zukauf");
    return copy("unknown", "unbekannt");
  }

  function cutText(h, deps, card) {
    const parts = [];
    if (card.in_deck) parts.push(copy("Nothing: already in the deck.", "Nichts: schon im Deck."));
    else if (card.cut) {
      const choices = card.cut_choices || [];
      parts.push(choices.length > 1
        ? h("select", {
          "aria-label": copy(`Cut for ${card.name}`, `Raus für ${card.name}`), dataset: { focus: `cut:${card.oracle_id}` },
          onchange: (event) => view.cuts.set(undoKey(deps, card), event.target.value),
        }, choices.map((item) => h("option", { value: item.card_id, selected: item.card_id === cutOf(deps, card).card_id }, item.name)))
        : h("strong", {}, card.cut.name));
      if (card.cut.origin === "cut_lab") parts.push(h("span", { class: "note recommend-inferred" }, copy("Suggestion from “Cuts”, not from the guide", "Vorschlag aus „Kürzen“, nicht aus dem Guide")));
    } else parts.push(copy("No card suggested.", "Keine Karte vorgeschlagen."));
    if (card.cut_hint) parts.push(h("span", { class: "note recommend-inferred" }, copy("Research note: ", "Hinweis aus der Recherche: ") + said(card.cut_hint)));
    return parts;
  }

  const taken = (deps, card) => {
    const record = view.undo.get(undoKey(deps, card));
    return Boolean(record && deps.qty(record.added.card_id));
  };

  function action(h, deps, card) {
    const focus = `act:${card.oracle_id}`;
    const button = (label, run, extra) => h("button", { type: "button", class: "small", dataset: { focus }, onclick: () => { view.focus = focus; run(); }, ...extra }, label);
    if (taken(deps, card)) return button(copy("Undo", "Rückgängig"), () => undo(deps, card));
    if (card.in_deck) return null;
    if (card.legality !== "legal" || !card.card_id) return h("span", { class: "note" }, copy("Card data unknown: cannot be added here.", "Kartendaten unbekannt: kann hier nicht übernommen werden."));
    const bound = card.source === "own" && !card.free;
    return [
      button(copy("Take over", "Übernehmen"), () => { adopt(deps, card).catch((error) => deps.toast(deps.fail(error, true))); }, { disabled: bound }),
      bound ? h("span", { class: "note" }, copy("No free copy.", "Keine freie Kopie.")) : null,
    ];
  }

  function row(h, deps, data, card) {
    const preview = card.image ? { card_id: card.card_id, name: card.name, has_image: true, image_url_front: card.image } : null;
    const open = async () => {
      const found = await poolCard(deps, card);
      if (found) deps.openCard(found);
    };
    const name = card.card_id
      ? h("button", { type: "button", class: "recommend-name", dataset: { focus: `name:${card.oracle_id}` }, onclick: () => { open().catch((error) => deps.toast(deps.fail(error, true))); } }, card.name)
      : h("strong", { class: "recommend-name" }, card.name);
    if (preview) deps.hoverPreview(name, preview);
    return h("li", { class: "card-box" },
      h("h4", {}, name, card.in_deck ? h("span", { class: "pill good" }, copy("Already in deck", "Schon im Deck")) : null),
      h("p", {}, h("span", { class: "pill" }, card.basis === "guide" ? copy("Source: guide or article", "Quelle: Guide oder Artikel") : copy("Source: deck data only", "Quelle: nur Deckdaten"))),
      h("dl", { class: "recommend-terms" },
        term(h, copy("Task", "Aufgabe"), said(card.task)),
        term(h, copy("Why", "Warum"), said(card.why)),
        term(h, copy("Cut for it", "Raus dafür"), cutText(h, deps, card)),
        term(h, copy("Source", "Quelle"), sourceList(h, data, card.sources)),
        term(h, copy("Owned", "Besitz"), ownership(card)),
        term(h, copy("Card rating (model judgement)", "Kartenbewertung (Modellurteil)"),
          card.rating ? `${card.rating.tier} ${num(card.rating.value)} (${num(card.rating.players)}P)` : copy("unknown", "unbekannt"))),
      h("div", { class: "actions" }, action(h, deps, card),
        card.tam_note ? h("button", { type: "button", class: "small ghost", dataset: { focus: `note:${card.oracle_id}` }, onclick: () => deps.openTamNote(card.name) }, copy("Note in the Tam guide", "Notiz im Tam-Leitfaden")) : null));
  }

  return { render };
})();
