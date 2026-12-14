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
  function datedPrice(value) {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const day = new Date(value + "T00:00:00Z");
    return Number.isFinite(day.getTime()) && day.toISOString().slice(0, 10) === value;
  }
  const validCents = value => Number.isSafeInteger(value) && value >= 1 && value <= 100000000;
  function priceAmount(copy, cents) {
    return new Intl.NumberFormat(copy("en-GB", "de-DE"),
      {minimumFractionDigits: 2, maximumFractionDigits: 2}).format(cents / 100) + " EUR";
  }
  function selectedGuide(h, copy, guide) {
    const unknown = () => h("p", {class: "note", "data-tam-finder-price": "unknown"},
      copy("Reference price unknown.", "Richtpreis unbekannt."));
    if (guide?.currency !== "EUR" || !validCents(guide.eur_cents) || !datedPrice(guide.as_of)) {
      return unknown();
    }
    let source;
    let finish = "";
    if (guide.source === "cardmarket_guide" && guide.basis === "trend") {
      source = copy("Cardmarket EUR Trend", "Cardmarket EUR Trend");
      const printing = guide.printing;
      if (guide.finish === null && printing == null && guide.collection_basis == null) {
        finish = " · " + copy("Unknown finish", "Finish unbekannt");
      } else if (printing && Number.isSafeInteger(printing.product_id) && printing.product_id > 0 &&
          typeof printing.scryfall_id === "string" && ID.test(printing.scryfall_id) &&
          typeof printing.set_code === "string" && printing.set_code.trim() &&
          typeof printing.collector_number === "string" && printing.collector_number.trim() &&
          ["nonfoil", "foil"].includes(guide.finish)) {
        finish = " · " + (guide.finish === "foil" ? "Foil" : copy("Nonfoil", "Nicht-Foil")) + " · " +
          `${printing.set_code.toUpperCase()} ${printing.collector_number} · ` +
          copy(`Product ${printing.product_id}`, `Produkt ${printing.product_id}`);
      } else {
        return unknown();
      }
    } else if (guide.source === "scryfall_finder_estimate" && guide.basis === "estimate" &&
        guide.printing == null && guide.collection_basis == null && ["nonfoil", "foil_fallback"].includes(guide.finish)) {
      source = copy("Scryfall price estimate", "Scryfall-Richtpreis (Näherung)");
      if (guide.finish === "foil_fallback") {
        finish = " · " + copy("Foil (no nonfoil estimate)", "Foil (kein Nicht-Foil-Richtwert)");
      } else {
        finish = " · " + copy("Nonfoil", "Nicht-Foil");
      }
    } else {
      return unknown();
    }
    if (guide.collection_basis === "exact") {
      source += " · " + copy("Owned printing", "Sammlungsdruck");
    } else if (guide.collection_basis === "approximate") {
      source += " · " + copy("Collection estimate from the cheapest evidenced variant",
        "Sammlungsnäherung anhand der günstigsten belegten Variante");
    } else if (guide.collection_basis != null) {
      return unknown();
    }
    return h("p", {class: "note", "data-tam-finder-price": guide.source},
      source + " · " + priceAmount(copy, guide.eur_cents) + " · " + copy("As of", "Stand") + " " + guide.as_of + finish);
  }
  function ownedDetails(h, copy, quote) {
    return h("details", {}, h("summary", {},
      copy("Already owned · Show collection value", "Schon vorhanden · Sammlungswert anzeigen")), quote);
  }
  function selectedBudget(h, copy, oracle, answer) {
    const unavailable = () => h("p", {class: "note", "data-tam-budget-result": "unknown"},
      copy("No owned or verified lower-price alternative found for the same job.",
        "Keine vorhandene oder nachweislich günstigere Karte für dieselbe Aufgabe gefunden."));
    const alternative = answer?.alternative;
    if (answer?.oracle_id !== oracle || !validCard(alternative) ||
        alternative.oracle_id === oracle || !alternative.name.trim() || alternative.name.length > 256) {
      return unavailable();
    }
    if (alternative.kind === "owned") return h("p", {class: "note", "data-tam-budget-result": "owned"},
      copy("Already owned", "Schon vorhanden") + ": " + alternative.name + (alternative.in_draft === true
        ? " · " + copy("Already in this list", "Bereits in dieser Liste") : ""));
    if (alternative.kind !== "cheaper" || alternative.source !== "scryfall_finder_estimate" ||
        alternative.finish !== "nonfoil" || alternative.currency !== "EUR" || !datedPrice(alternative.as_of) ||
        !validCents(alternative.eur_cents) || !validCents(alternative.reference_eur_cents) ||
        alternative.eur_cents >= alternative.reference_eur_cents) return unavailable();
    // This second read compares two estimates, not the trend in the detail above.
    return h("p", {class: "note", "data-tam-budget-result": "cheaper"},
      copy("Scryfall estimates · Nonfoil · As of ", "Scryfall-Schätzwerte · Nicht-Foil · Stand ") +
      alternative.as_of + " · " + copy("Selected card: ", "Gewählte Karte: ") +
      priceAmount(copy, alternative.reference_eur_cents) + " · " + alternative.name + ": " +
      priceAmount(copy, alternative.eur_cents));
  }
  function selectedCardAction(h, copy, open, card, selectionLive) {
    return h("button", {
      type: "button", class: "small", onclick: event => {
        if (selectionLive()) open(card, event.currentTarget, selectionLive);
      },
    }, copy("Images & markers", "Bilder und Markierungen"));
  }
  // TAM-SELECTED-GUIDE-END

  // The editor supplies its current authority and adopts only an exact confirmation.
  async function addDraftCard({api, scope, hasCard, count, apply}, before, oracle) {
    if (!same(scope(), before)) return false;
    const {epoch, ...target} = before;
    let answer;
    try {
      answer = await api("/api/tam/shortlist/draft", "POST", {...target, oracle_id: oracle});
    } catch (error) {
      if (!same(scope(), before)) return false;
      throw error;
    }
    if (!same(scope(), before)) return false;
    if (answer?.draft !== true || answer.oracle_id !== oracle ||
        !["deck_id", "branch", "revision_id"].every(key => answer[key] === target[key]) ||
        typeof answer.draft_stamp !== "string" ||
        !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$/.test(answer.draft_stamp) ||
        answer.draft_stamp === target.draft_stamp || answer.quantity !== 1 ||
        answer.deck_cards !== count() + 1 || !hasCard(answer.card_id, oracle)) throw new Error();
    apply(answer.card_id, answer.draft_stamp);
    return true;
  }

  // Render only the already authorized selected-card payload. Even here an image
  // is a separate, explicit browser operation, with no referrer or credentials.
  function selectedImages(h, copy, answer, fresh) {
    const imageBox = h("div", {});
    const imageButtons = h("div", {class: "actions"});
    for (const face of ["front", "back"]) {
      const url = imageUrl(answer.card["image_" + face]);
      if (!url) continue;
      const label = face === "front" ? copy("Show front image", "Vorderseitenbild anzeigen")
        : copy("Show back image", "Rückseitenbild anzeigen");
      imageButtons.append(h("button", {type: "button", class: "small", onclick: () => {
        if (!fresh()) return;
        const image = h("img", {referrerPolicy: "no-referrer", crossOrigin: "anonymous",
          alt: `${answer.card.name} · ${label}`, width: 160});
        image.addEventListener("error", () => {
          if (fresh() && imageBox.firstChild === image)
            imageBox.replaceChildren(copy("Image unavailable.", "Bild nicht verfügbar."));
        }, {once: true});
        imageBox.replaceChildren(image);
        image.src = url;
      }}, label));
    }
    return imageButtons.childNodes.length ? h("div", {class: "tam-card-images"}, imageButtons, imageBox) : null;
  }

  function panel({h, api, copy, scope, live, addToDraft, draftAdded, compareCard}) {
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

    async function openCard(card, anchor, selectionLive, onSelectedExtras) {
      if (!validCard(card)) return;
      const current = begin(anchor, copy("Card shortlist markers", "Merkliste: Kartenmarkierungen"), selectionLive);
      if (!current) return;
      const oracle = card.oracle_id;
      const controls = h("div", {class: "actions"});
      const buttons = new Map();
      let values = null;
      let addBlocked = false;
      const add = addToDraft ? h("button", {
        type: "button", class: "small", "data-action": "tam-draft", hidden: true, onclick: addSelected,
      }, copy("Add to current draft", "Zum aktuellen Entwurf hinzufügen")) : null;
      const marked = () => values && [...values.values()].some(state => state.enabled);
      const cardLabel = h("p", {}, card.name);
      current.body.append(cardLabel);
      if (add) {
        const hint = h("p", {id: "tam-draft-requirements", class: "note"}, copy(
          "Mark a card to reveal the add button. Adding requires an available copy in your collection. “Consider buying” only saves a marker.",
          "Nach dem Markieren erscheint „Zum aktuellen Entwurf hinzufügen“. Dafür brauchst du ein freies Exemplar in deiner Sammlung. „Kauf erwägen“ merkt die Karte nur vor."));
        add.setAttribute("aria-describedby", hint.id);
        current.body.append(hint);
      }
      current.body.append(controls);
      function showValues(next) {
        if (!next) throw new Error();
        values = next;
        for (const [marker, button] of buttons) button.setAttribute("aria-pressed", String(values.get(marker).enabled));
        if (add) add.hidden = !marked();
      }
      function setBusy(busy) {
        current.busy = busy;
        for (const button of buttons.values()) button.setAttribute("aria-disabled", String(busy));
        if (add) add.setAttribute("aria-disabled", String(busy || addBlocked));
      }
      async function addSelected() {
        const key = writeKey(current);
        if (!fresh(current) || !marked() || current.busy || addBlocked || pendingWrites.has(key)) return recheck();
        setBusy(true);
        current.status.textContent = copy("Adding to the draft…", "Karte wird zum Entwurf hinzugefügt…");
        const action = addToDraft(current.scope, oracle);
        const wait = action.catch(() => {});
        pendingWrites.set(key, wait);
        const reload = () => copy("The draft changed. Reload the variant before trying again.",
          "Der Entwurf hat sich geändert. Lade die Variante neu, bevor du es erneut versuchst.");
        try {
          if (await action) draftAdded(cardLabel.textContent);
          else if (fresh(current)) current.status.textContent = reload();
        } catch (error) {
          if (!fresh(current)) return recheck();
          addBlocked = true;
          if (error?.detail === "already_in_draft") {
            current.status.textContent = copy("Already in this draft. Nothing changed.",
              "Schon in diesem Entwurf. Nichts geändert.");
          } else if (error?.detail === "stale_variant" || error?.detail === "variant_unavailable") {
            current.status.textContent = reload();
          } else if (error?.detail === "card_not_shortlisted") {
            current.status.textContent = copy("This card is no longer marked. Reopen the shortlist.",
              "Diese Karte ist nicht mehr markiert. Öffne die Merkliste erneut.");
          } else if (error?.detail === "draft_card_identity_unconfirmed") {
            current.status.textContent = copy(
              "This draft has a card with the same full name but no confirmed identity. Nothing changed.",
              "Im Entwurf steht eine Karte mit demselben vollständigen Namen, aber ohne bestätigte Identität. Nichts geändert.");
          } else if (error?.detail === "draft_card_identity_conflict") {
            current.status.textContent = copy("The inventory does not consistently identify this card. Nothing changed.",
              "Die Sammlung weist diese Karte nicht eindeutig aus. Nichts geändert.");
          } else if (error?.detail === "draft_collection_unconfirmed") {
            current.status.textContent = copy("A free copy in the collection could not be confirmed.",
              "Eine freie Kopie in der Sammlung konnte nicht bestätigt werden.");
          } else if (error?.detail === "draft_card_not_collected") {
            current.status.textContent = copy("No matching inventory entry.",
              "Kein passender Eintrag in der Sammlung.");
          } else if (error?.status === 409 && typeof error.detail === "string" && typeof StudioUI !== "undefined") {
            current.status.textContent = copy(StudioUI.englishError(error), error.detail);
          } else {
            current.status.textContent = copy("Addition not confirmed. Reload the draft before trying again.",
              "Hinzufügen nicht bestätigt. Lade den Entwurf neu, bevor du es erneut versuchst.");
          }
        } finally {
          if (pendingWrites.get(key) === wait) pendingWrites.delete(key);
          if (fresh(current)) setBusy(values === null);
        }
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
        cardLabel.textContent = answer.card.name;
        for (const marker of keys) {
          const button = h("button", {type: "button", class: "small", onclick: () => change(marker)},
            copy(...labels[marker]));
          buttons.set(marker, button); controls.append(button);
        }
        if (add) controls.append(add);
        showValues(statesOf(answer));
        current.status.textContent = copy("Marking a card does not edit the deck.",
          "Eine Markierung ändert das Deck nicht.");
        const displayedGuide = answer.purchase_eligible === true ? selectedGuide(h, copy, answer.guide) : null;
        const collectionGuide = ["exact", "approximate"].includes(answer.collection_guide?.collection_basis)
          ? selectedGuide(h, copy, answer.collection_guide) : null;
        if (displayedGuide) current.body.append(displayedGuide);
        else if (collectionGuide) current.body.append(ownedDetails(h, copy, collectionGuide));
        if (answer.purchase_eligible === true && answer.budget_available === true) {
          const budgetResult = h("div", {role: "status", "aria-live": "polite"});
          let checking = false;
          const button = h("button", {
            type: "button", class: "small", "data-action": "tam-budget-alternative",
            onclick: async () => {
              if (!fresh(current) || section.hidden) return recheck();
              if (checking || current.busy) return;
              checking = true;
              button.setAttribute("aria-disabled", "true");
              budgetResult.textContent = copy("Checking alternative…", "Alternative wird geprüft…");
              try {
                const result = await get(current, {oracle_id: oracle, selection: "budget"});
                if (fresh(current) && !section.hidden) {
                  budgetResult.replaceChildren(selectedBudget(h, copy, oracle, result));
                }
              } catch (_error) {
                if (fresh(current) && !section.hidden) {
                  budgetResult.textContent = copy("Reopen the current card to check its alternative.",
                    "Öffne die aktuelle Karte erneut, um ihre Alternative zu prüfen.");
                }
              } finally {
                checking = false;
                if (fresh(current)) button.setAttribute("aria-disabled", "false");
              }
            },
          }, copy("Check same-job alternative", "Alternative für dieselbe Aufgabe prüfen"));
          controls.append(button);
          current.body.append(budgetResult);
        }
        const images = selectedImages(h, copy, answer, () => fresh(current));
        if (images) current.body.append(images);
        const faces = {front:imageUrl(answer.card.image_front), back:imageUrl(answer.card.image_back)};
        const selectedExtras = (authorized, ownership) => authorized() ? {
          faces, annotation: ownership === "not_owned" && displayedGuide ? displayedGuide.cloneNode(true)
            : ownership === "owned" && collectionGuide && !displayedGuide
              ? ownedDetails(h, copy, collectionGuide.cloneNode(true)) : null,
        } : null;
        onSelectedExtras?.(selectedExtras);
        let comparing = false;
        if (compareCard) controls.append(h("button", {type: "button", class: "small",
          onclick: async event => {
            if (!fresh(current)) return recheck();
            if (comparing) return;
            const button = event.currentTarget;
            // Keep the focused control in the dialog while a request is pending.
            comparing = true;
            button.setAttribute("aria-disabled", "true");
            try {
              await compareCard(answer.card, current.scope, () => fresh(current), selectedExtras);
            } catch (_error) {
              if (fresh(current)) current.status.textContent = copy(
                "Card unavailable for comparison.", "Karte für den Vergleich nicht verfügbar.");
            } finally {
              comparing = false;
              if (fresh(current)) button.setAttribute("aria-disabled", "false");
            }
          }}, copy("Compare this card", "Diese Karte vergleichen")));
      } catch (_error) {
        if (fresh(current)) current.status.textContent = unavailable();
      }
    }
    return {section, opener, recheck, openCard, close,
      cardAction: (card, selectionLive) => selectedCardAction(h, copy, openCard, card, selectionLive)};
  }

  return {panel, addDraftCard};
})();
