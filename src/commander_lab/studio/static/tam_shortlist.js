"use strict";
// Private, explicit shortlist actions under the current TAM Finder view.
const StudioTamShortlist = (() => {
  const ID = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;
  const labels = {
    interesting: ["Interesting", "Interessant"],
    test: ["Test", "Testen"],
    consider_buying: ["Consider buying", "Kauf erwägen"],
  };
  const keys = Object.keys(labels);
  // The dialog can be closed while a save is in flight. A new read of that
  // same variant must wait for the outcome, without blocking a sibling.
  const pendingWrites = new Map();
  const writeKey = current => JSON.stringify([current.scope.deck_id, current.scope.branch]);
  const scopeKeys = ["deck_id", "branch", "revision_id", "draft_stamp", "epoch"];
  const same = (a, b) => a && b && scopeKeys.every(key => a[key] === b[key]);
  const statesOf = answer => {
    const states = answer?.states;
    if (!Array.isArray(states) || states.length !== keys.length) return null;
    const values = new Map(states.map(item => [item?.marker, item]));
    return keys.every(key => typeof values.get(key)?.enabled === "boolean" &&
      Number.isSafeInteger(values.get(key).generation) && values.get(key).generation >= 0) ? values : null;
  };
  const validCard = card => typeof card?.oracle_id === "string" && ID.test(card.oracle_id) && typeof card.name === "string";
  function imageUrl(value) {
    if (typeof value !== "string") return null;
    try {
      const url = new URL(value);
      return url.origin === "https://cards.scryfall.io" && !url.username && !url.password ? url.href : null;
    } catch (_error) { return null; }
  }

  // TAM-SELECTED-GUIDE-BEGIN
  function selectedGuide(h, copy, guide) {
    const unknown = () => h("p", {class: "note"}, copy("Guide price unknown.", "Richtpreis unbekannt."));
    if (guide?.source !== "cardmarket_guide" || guide.currency !== "EUR" ||
        !Number.isSafeInteger(guide.eur_cents) || guide.eur_cents < 1 || guide.eur_cents > 100000000 ||
        typeof guide.as_of !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(guide.as_of)) return unknown();
    const amount = new Intl.NumberFormat(copy("en-GB", "de-DE"),
      {"style": "currency", currency: "EUR", currencyDisplay: "code"}).format(guide.eur_cents / 100);
    let line;
    if (guide.basis === "low" && ["nonfoil", "foil"].includes(guide.finish)) {
      const finish = guide.finish === "foil" ? "Foil" : copy("Nonfoil", "Nicht-Foil");
      line = copy(`Cardmarket guide from ${amount} (${finish})`, `Cardmarket-Richtwert ab ${amount} (${finish})`);
    } else if (guide.basis === "trend" && guide.finish === null) {
      line = copy(`Cardmarket guide trend: ${amount}`, `Cardmarket-Richtwert (Trend): ${amount}`);
    } else return unknown();
    return h("p", {class: "note"}, `${line} · ${copy("As of", "Stand")} ${guide.as_of} · ${copy(
      "No seller country, language or condition filters.", "Ohne Filter für Verkäuferland, Sprache und Zustand."
    )}`);
  }
  function selectedCardAction(h, copy, open, card, selectionLive) {
    return h("button", {
      type: "button", class: "small", onclick: event => {
        if (selectionLive()) open(card, event.currentTarget, selectionLive);
      },
    }, copy("Images, guide price & markers", "Bilder, Richtpreis und Markierungen"));
  }
  // TAM-SELECTED-GUIDE-END

  function panel({h, api, copy, scope, live}) {
    let view = null;
    const section = h("section", {hidden: true, "aria-labelledby": "tam-shortlist-heading"});
    const opener = h("button", {type: "button", class: "small", id: "tam-shortlist-open",
      onclick: event => openList(event.currentTarget)});
    opener.textContent = copy("Variant shortlist", "Merkliste der Variante");
    const fresh = current => view === current && section.isConnected && live() &&
      current.selectionLive() && same(scope(), current.scope);
    const unavailable = () => copy("Wait for the current Tam variant, then reopen the shortlist.",
      "Warte auf die aktuelle Tam-Variante und öffne die Merkliste erneut.");
    function close(restore = false) {
      const previous = view;
      view = null;
      section.hidden = true;
      section.replaceChildren();
      if (restore) (previous?.anchor?.isConnected ? previous.anchor : opener)?.focus();
    }
    function recheck() {
      if (view?.scope && !fresh(view)) close(section.contains(document.activeElement));
    }
    function begin(anchor, name, selectionLive = () => true) {
      if (!live() || !selectionLive()) return null;
      const title = h("h3", {id: "tam-shortlist-heading", tabIndex: -1}, name);
      const status = h("p", {role: "status", "aria-live": "polite"});
      const body = h("div", {});
      const back = h("button", {type: "button", class: "small", onclick: () => close(true)},
        copy("Back to Finder", "Zurück zum Finder"));
      const current = {scope: scope(), anchor, title, status, body, busy: false, selectionLive};
      view = current;
      section.replaceChildren(title, back, status, body);
      section.hidden = false;
      title.focus();
      status.textContent = current.scope ? copy("Loading shortlist…", "Merkliste wird geladen…") : unavailable();
      return current.scope ? current : null;
    }
    function params(current, extra = {}) {
      const {epoch, ...persisted} = current.scope;
      return {...persisted, ...extra};
    }
    const get = (current, extra) => api("/api/tam/shortlist?" + new URLSearchParams(params(current, extra)));

    async function openList(anchor, after = "") {
      const current = begin(anchor, copy("Variant shortlist", "Merkliste der Variante"));
      if (!current) return;
      try {
        await pendingWrites.get(writeKey(current));
        if (!fresh(current)) return recheck();
        const answer = await get(current, after ? {after} : {});
        if (!fresh(current)) return recheck();
        if (!Array.isArray(answer.cards) || answer.cards.some(row => !validCard(row?.card) || !statesOf(row))) throw new Error();
        current.status.textContent = answer.cards.length ? "" : copy("No marked cards on this page.",
          "Keine markierten Karten auf dieser Seite.");
        current.body.append(h("ul", {}, ...answer.cards.map(row => h("li", {},
          h("button", {type: "button", class: "small", onclick: event => openCard(row.card, event.currentTarget)},
            row.card.name),
          " ", row.states.filter(item => item.enabled).map(item => copy(...labels[item.marker])).join(" · ")))));
        if (typeof answer.next_after === "string" && ID.test(answer.next_after)) {
          current.body.append(h("button", {type: "button", class: "small",
            onclick: event => openList(opener, answer.next_after)}, copy("More", "Weitere")));
        }
      } catch (_error) {
        if (fresh(current)) current.status.textContent = unavailable();
      }
    }

    async function openCard(card, anchor, selectionLive) {
      if (!validCard(card)) return;
      const current = begin(anchor, copy("Card shortlist markers", "Merkliste: Kartenmarkierungen"), selectionLive);
      if (!current) return;
      const oracle = card.oracle_id;
      const controls = h("div", {class: "actions"});
      const buttons = new Map();
      let values = null;
      current.body.append(h("p", {}, card.name), controls);
      function showValues(next) {
        if (!next) throw new Error();
        values = next;
        for (const [marker, button] of buttons) button.setAttribute("aria-pressed", String(values.get(marker).enabled));
      }
      function setBusy(busy) {
        current.busy = busy;
        for (const button of buttons.values()) button.setAttribute("aria-disabled", String(busy));
      }
      async function change(marker) {
        if (!fresh(current) || !values || current.busy || pendingWrites.has(writeKey(current))) return recheck();
        const before = values.get(marker);
        const enabled = !before.enabled;
        setBusy(true);
        current.status.textContent = copy("Saving marker…", "Markierung wird gespeichert…");
        const action = api("/api/tam/shortlist", "PUT",
          params(current, {oracle_id: oracle, marker, enabled, expected_generation: before.generation}));
        const key = writeKey(current);
        const wait = action.catch(() => {});
        pendingWrites.set(key, wait);
        try {
          const result = await action;
          if (!fresh(current)) return recheck();
          if (result.marker !== marker || result.enabled !== enabled ||
              !Number.isSafeInteger(result.generation) || result.generation !== before.generation + 1) throw new Error();
          values.set(marker, result);
          showValues(values);
          current.status.textContent = copy("Marker saved. The deck is unchanged.",
            "Markierung gespeichert. Das Deck bleibt unverändert.");
        } catch (_error) {
          if (!fresh(current)) return recheck();
          values = null; // Never send another edit based on an unconfirmed state.
          current.status.textContent = copy("Marker not confirmed. Reopen this card to check.",
            "Markierung nicht bestätigt. Öffne diese Karte erneut.");
        } finally {
          if (pendingWrites.get(key) === wait) pendingWrites.delete(key);
          if (fresh(current)) setBusy(values === null);
        }
      }
      try {
        await pendingWrites.get(writeKey(current));
        if (!fresh(current)) return recheck();
        const answer = await get(current, {oracle_id: oracle, selection: "detail"});
        if (!fresh(current)) return recheck();
        if (!validCard(answer.card) || answer.card.oracle_id !== oracle || !statesOf(answer)) throw new Error();
        for (const marker of keys) {
          const button = h("button", {type: "button", class: "small", onclick: () => change(marker)},
            copy(...labels[marker]));
          buttons.set(marker, button); controls.append(button);
        }
        showValues(statesOf(answer));
        current.status.textContent = copy("Markers only; they do not edit the deck.",
          "Nur Markierungen; das Deck bleibt unverändert.");
        const imageBox = h("div", {});
        const imageButtons = h("div", {class: "actions"});
        for (const face of ["front", "back"]) {
          const url = imageUrl(answer.card["image_" + face]);
          if (!url) continue;
          const label = face === "front" ? copy("Show front image", "Vorderseitenbild anzeigen")
            : copy("Show back image", "Rückseitenbild anzeigen");
          imageButtons.append(h("button", {type: "button", class: "small", onclick: () => {
            if (!fresh(current)) return recheck();
            const image = h("img", {referrerPolicy: "no-referrer", alt: `${answer.card.name} · ${label}`, width: 160, src: url});
            image.addEventListener("error", () => {
              if (fresh(current) && imageBox.firstChild === image)
                imageBox.replaceChildren(copy("Image unavailable.", "Bild nicht verfügbar."));
            }, {once: true});
            imageBox.replaceChildren(image);
          }}, label));
        }
        current.body.append(selectedGuide(h, copy, answer.guide));
        if (imageButtons.childNodes.length) current.body.append(imageButtons, imageBox);
      } catch (_error) {
        if (fresh(current)) current.status.textContent = unavailable();
      }
    }
    return {section, opener, recheck, openCard, close,
      cardAction: (card, selectionLive) => selectedCardAction(h, copy, openCard, card, selectionLive)};
  }

  return {panel};
})();
