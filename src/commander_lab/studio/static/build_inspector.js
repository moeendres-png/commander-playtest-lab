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
  const legacyOpenCard = openCard;
  let pending = null;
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
    const restore = !docked && panel.parentNode === sidebar && panel.contains(document.activeElement);
    if (docked && dialog.open) dialog.close();
    if (panel.parentNode !== (docked ? sidebar : dialog)) (docked ? sidebar : dialog).append(panel);
    const widthChanged = sidebar.hidden === docked;
    sidebar.hidden = !docked;
    if (widthChanged) StudioWorkbench.applyDeckWidth();
    close.hidden = docked;
    if (restore) restoreOrigin();
  }

  function focusable(node) {
    return node?.isConnected && !node.disabled && node.getClientRects().length > 0;
  }

  function restoreOrigin() {
    const original = origin?.control;
    if (focusable(original)) {
      original.focus({ preventScroll: true });
      return;
    }
    const updated = origin && [...origin.region.querySelectorAll(triggers)].find(control =>
      control.tabIndex >= 0 && focusable(control) &&
      (control.dataset.inspectorId || control.closest("[data-card-id]")?.dataset.cardId) === origin.cardId);
    const card = origin && state.byId.get(origin.cardId);
    const unique = card && [...state.byId.values()].filter(entry => entry.name === card.name).length === 1;
    const named = unique ? [...origin.region.querySelectorAll(".inspector-name")].filter(button =>
      button.firstChild?.textContent?.replace(/^★ /, "").trim() === card.name) : [];
    const target = [updated, named.length === 1 ? named[0] : null, $("q"), $("filter-toggle"), $("branch-select")]
      .find(focusable);
    target?.focus({ preventScroll: true });
  }

  function showDetails(entry, returnButton) {
    const wasDialog = dialog.open;
    if (wasDialog) dialog.close();
    void legacyOpenCard(entry);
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
    const rating = h("p", { class: "inspector-type inspector-rating" });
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
      const rated = entry && ratingForCard(entry);
      const summary = rated ? ratingSummaryText(rated) : "";
      const marks = rated && Array.isArray(rated.rating_parts) && rated.rating_parts.length === 5
        ? ` · ${rated.rating_parts.map(mark => StudioUI.num(mark, mark % 1 ? 1 : 0)).join("/")}` : "";
      rating.hidden = !summary;
      rating.replaceChildren(h("strong", {}, summary ? `${rated.rating_tier} · ${summary}${marks}` : ""), summary && rated.rating_reason ? ` – ${rated.rating_reason}` : "");
      minus.disabled = !editable(entry) || qty(entry.card_id) < 1;
      plus.disabled = !editable(entry) || qty(entry.card_id) >= maxCopies(entry);
      more.disabled = !entry;
    };
    content.replaceChildren(
      h("div", { class: "inspector-card-heading" }, h("h3", {}, card.name), type, mana(card.mana_cost)),
      rating, media, flip, text,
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
    for (const cell of document.querySelectorAll("#pool-body td.name, #deck-body .row .nm")) {
      if (cell.firstElementChild?.classList.contains("inspector-name")) continue;
      cell.append(h("button", { type: "button", class: "inspector-name" }, [...cell.childNodes]));
    }
  }

  function repeatedActivation(event) {
    return event.repeat && ["Enter", " "].includes(event.key);
  }

  function captureCardTrigger(event) {
    if (state.tab === "sim" || event.defaultPrevented || event.type === "click" && event.button !== 0) return;
    const target = event.target.closest?.(triggers);
    if (!target || target.matches(".stack-card") && event.target.closest("button")) return;
    if (repeatedActivation(event)) {
      event.preventDefault();
      return;
    }
    if (event.type === "keydown" && (!target.matches(".stack-card") || !["Enter", " "].includes(event.key))) return;
    const control = target.closest(".tile")?.querySelector(".tile-name")
      || target.querySelector(".inspector-name") || target;
    const trigger = { event, control, region: target.closest("#pool-body, #deck-body") };
    pending = trigger;
    // The existing grid, table and deck handlers supply the exact card in this event.
    // Clear the one-shot handoff even if a disabled or interrupted handler did not run.
    setTimeout(() => { if (pending === trigger) pending = null; }, 0);
  }

  openCard = async function inspectOrOpen(card, ...args) {
    const trigger = pending;
    if (!trigger || args.length || state.byId.get(card?.card_id) !== card) {
      return legacyOpenCard(card, ...args);
    }
    pending = null;
    trigger.control.dataset.inspectorId = card.card_id;
    origin = { ...trigger, cardId: card.card_id };
    selected = card.card_id;
    draw(card);
    if (!useSidebar()) {
      if (!dialog.open) dialog.showModal();
      close.focus();
    } else {
      heading.tabIndex = -1;
      heading.focus({ preventScroll: true });
    }
  };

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
  const workspace = document.querySelector("main");
  for (const kind of ["click", "keydown"]) {
    workspace.addEventListener(kind, captureCardTrigger, true);
    workspace.addEventListener(kind, event => {
      if (pending?.event === event) pending = null;
    });
  }
  wide.addEventListener("change", refresh);
  draw(null);
  refresh();
})();
