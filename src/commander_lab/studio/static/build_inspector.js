"use strict";

// View-only selection. Use the same card records and deck actions as BUILD.
(() => {
  const sidebar = $("build-inspector");
  const dialog = $("build-inspector-dialog");
  const wide = window.matchMedia("(min-width: 1181px)");
  const heading = h("h2", { id: "inspector-heading" }, buildCopy("Card inspector", "Karteninspektor"));
  const close = h("button", { type: "button", class: "ghost", onclick: () => dialog.close() },
    buildCopy("Close", "Schließen"));
  const content = h("div", { class: "inspector-content" });
  const panel = h("div", { class: "inspector-panel" },
    h("header", { class: "inspector-header" }, heading, close), content);
  const empty = buildCopy("Choose a card from the pool or the deck.", "Wähle eine Karte aus dem Pool oder dem Deck.");
  const triggers = "#pool-body .tile-name, #pool-body .tile-media img, #pool-body .tile-media .fallback, #pool-body td.name, #deck-body .stack-card, #deck-body .row .nm";
  let selected = null;
  let cardRecord = null;
  let origin = null;
  let variant = null;
  let layoutReady = false;
  let updateActions = () => {};

  function useSidebar() {
    return wide.matches && state.tab !== "sim";
  }

  function placePanel() {
    const docked = useSidebar();
    if (docked && dialog.open) dialog.close();
    if (panel.parentNode !== (docked ? sidebar : dialog)) (docked ? sidebar : dialog).append(panel);
    const widthChanged = sidebar.hidden === docked;
    sidebar.hidden = !docked;
    if (widthChanged) StudioWorkbench.applyDeckWidth();
    close.hidden = docked;
  }

  function cardFrom(control) {
    const id = control.closest("[data-card-id]")?.dataset.cardId;
    if (id) return state.byId.get(id);
    // Table and text-list names have no card ID. Let their original handler
    // disambiguate if two catalog entries have the same visible name.
    const name = control.firstChild?.textContent?.replace(/^★ /, "").trim();
    if (!name) return null;
    const matches = [...state.byId.values()].filter(card => card.name === name);
    return matches.length === 1 ? matches[0] : null;
  }

  function focusable(node) {
    return node?.isConnected && !node.disabled && node.getClientRects().length > 0;
  }

  function restoreOrigin() {
    const original = origin?.control;
    const updated = origin && [...origin.region.querySelectorAll(triggers)].find(control =>
      control.tabIndex >= 0 && focusable(control) && cardFrom(control)?.card_id === origin.cardId);
    const target = [original, updated, $("q"), $("filter-toggle"), $("branch-select")]
      .find(focusable);
    target?.focus({ preventScroll: true });
  }

  function showDetails(entry, returnButton) {
    const wasDialog = dialog.open;
    if (wasDialog) dialog.close();
    void openCard(entry);
    const modal = $("modal");
    const box = $("modal-box");
    const priorTabIndex = box.getAttribute("tabindex");
    box.tabIndex = -1;
    box.focus({ preventScroll: true });
    const closeObserver = new MutationObserver(() => {
      if (!modal.hidden) return;
      closeObserver.disconnect();
      if (priorTabIndex === null) box.removeAttribute("tabindex");
      else box.setAttribute("tabindex", priorTabIndex);
      if (!wasDialog && focusable(returnButton)) returnButton.focus({ preventScroll: true });
      else restoreOrigin();
    });
    closeObserver.observe(modal, { attributes: true, attributeFilter: ["hidden"] });
  }

  function draw(card) {
    cardRecord = card;
    if (!card) {
      content.replaceChildren(h("p", { class: "inspector-empty" }, empty));
      updateActions = () => {};
      return;
    }
    const media = h("div", { class: "inspector-media" });
    const text = h("p", { class: "inspector-oracle" });
    const type = h("p", { class: "muted inspector-type" }, card.type_line);
    const raw = typeof card.text === "string" ? card.text : "";
    const faces = card.has_back ? raw.split("\n//\n") : [];
    let side = "front";
    const flip = h("button", { type: "button", class: "ghost", hidden: !card.has_back, onclick: () => {
      side = side === "front" ? "back" : "front";
      drawFace();
    }});
    function drawFace() {
      const back = side === "back";
      flip.textContent = back ? buildCopy("Show front", "Vorderseite anzeigen") : buildCopy("Show reverse", "Rückseite anzeigen");
      text.textContent = (faces.length === 2 ? faces[back ? 1 : 0] : raw)
        || buildCopy("No rules text.", "Kein Regeltext.");
      media.hidden = !card.has_image && !back;
      media.replaceChildren();
      if (media.hidden) return;
      const sideLabel = back ? buildCopy("reverse", "Rückseite") : buildCopy("front", "Vorderseite");
      const picture = h("img", { alt: card.name + " · " + sideLabel, referrerpolicy: "no-referrer" });
      picture.addEventListener("error", () => {
        if (picture.parentNode === media) {
          media.replaceChildren();
          media.hidden = true;
        }
      }, { once: true });
      media.append(picture);
      picture.src = cardImageUrl(card, side);
    }
    const count = h("span", { class: "inspector-count", role: "status" });
    const available = h("span", { class: "muted" });
    const current = () => state.byId.get(selected);
    const editable = entry => Boolean(entry && state.baseRevision && !branchLoading && !loadFailed
      && !state.commanderIds.includes(entry.card_id));
    let more;
    function change(delta) {
      const entry = current();
      if (!editable(entry)) return;
      const focus = document.activeElement;
      if (delta > 0 && qty(entry.card_id) < maxCopies(entry)) add(entry);
      if (delta < 0 && qty(entry.card_id) > 0) remove(entry);
      updateActions();
      if (focus?.disabled) more.focus();
    }
    const minus = h("button", { type: "button", onclick: () => change(-1) }, buildCopy("Remove", "Entfernen"));
    const plus = h("button", { type: "button", class: "primary", onclick: () => change(1) }, buildCopy("Add to deck", "Ins Deck"));
    more = h("button", { type: "button", class: "ghost", onclick: () => {
      const entry = current();
      if (!entry) return;
      showDetails(entry, more);
    }}, buildCopy("Full details & swaps", "Details & Tauschvorschläge"));
    updateActions = () => {
      const entry = current();
      const copies = entry ? qty(entry.card_id) + Number(state.commanderIds.includes(entry.card_id)) : 0;
      const label = buildCopy(`${copies} in deck`, `${copies} im Deck`);
      if (count.textContent !== label) count.textContent = label;
      available.textContent = entry?.in_collection !== false && Number.isInteger(entry?.available)
        ? buildCopy(`${entry.available} available`, `${entry.available} frei`)
        : buildCopy("Availability unknown", "Verfügbarkeit unbekannt");
      minus.disabled = !editable(entry) || qty(entry.card_id) < 1;
      plus.disabled = !editable(entry) || qty(entry.card_id) >= maxCopies(entry);
      more.disabled = !entry;
    };
    content.replaceChildren(
      h("div", { class: "inspector-card-heading" }, h("h3", {}, card.name), type, mana(card.mana_cost)),
      media, flip, text,
      h("div", { class: "inspector-inventory" }, count, available),
      h("div", { class: "inspector-actions" }, minus, plus), more
    );
    drawFace();
    updateActions();
  }

  function refresh() {
    placePanel();
    if (!layoutReady && state.baseRevision) {
      layoutReady = true;
      if (window.matchMedia("(min-width: 1181px) and (max-width: 1500px)").matches
        && !StudioUI.recall(FILTER_OPEN_KEY, "")) setFiltersOpen(false);
    }
    const next = JSON.stringify([state.deckId, state.branch]);
    if (variant !== next) {
      selected = null;
      variant = next;
      if (dialog.open) dialog.close();
    }
    const record = selected ? state.byId.get(selected) : null;
    if (record !== cardRecord) draw(record);
    else updateActions();
    for (const control of document.querySelectorAll("#pool-body td.name, #deck-body .row .nm")) {
      control.tabIndex = 0;
    }
  }

  function repeatedActivation(event) {
    return event.repeat && ["Enter", " "].includes(event.key);
  }

  function inspect(event) {
    if (state.tab === "sim" || event.defaultPrevented || event.type === "click" && event.button !== 0) return;
    const control = event.target.closest?.(triggers);
    if (!control || control.matches(".stack-card") && event.target.closest("button")) return;
    if (repeatedActivation(event)) {
      event.preventDefault();
      return;
    }
    if (event.type === "keydown" && (!["Enter", " "].includes(event.key) || control.matches("button"))) return;
    const card = cardFrom(control);
    if (!card) {
      if (event.type === "keydown" && control.matches("td.name, .nm")) {
        event.preventDefault();
        control.click();
      }
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    origin = {
      control: control.closest(".tile")?.querySelector(".tile-name") || control,
      region: control.closest("#pool-body, #deck-body"),
      cardId: card.card_id,
    };
    selected = card.card_id;
    draw(card);
    if (!useSidebar()) {
      if (!dialog.open) dialog.showModal();
      close.focus();
    } else {
      heading.tabIndex = -1;
      heading.focus({ preventScroll: true });
    }
  }

  dialog.addEventListener("keydown", event => {
    if (repeatedActivation(event)) event.preventDefault();
    event.stopPropagation();
  });
  dialog.addEventListener("close", () => {
    if ($("modal").hidden) restoreOrigin();
  });
  const observer = new MutationObserver(refresh);
  for (const region of [$("pool-body"), $("deck-body"), $("branch-select")]) observer.observe(region, { childList: true });
  observer.observe($("save-state"), { childList: true, characterData: true, subtree: true });
  document.querySelector("main").addEventListener("click", inspect, true);
  document.querySelector("main").addEventListener("keydown", inspect, true);
  wide.addEventListener("change", refresh);
  draw(null);
  refresh();
})();
