"use strict";
// Commander Studio: which commander the pages work on. Source-deck figures, EDHREC values and
// simulations are bound to one commander on the server; the pages always name it.

const StudioCommander = (() => {
  const KEY = "studio-commander";
  const FALLBACK = "Chulane, Teller of Tales";
  function stored() {
    try { return localStorage.getItem(KEY); } catch (error) { return null; }
  }
  const current = new URLSearchParams(location.search).get("commander") || stored() || FALLBACK;
  const shortName = (name) => name.split(",")[0];
  const copy = (en, de) => typeof StudioUI !== "undefined" && (StudioUI.workspacePageEnglish?.() ?? StudioUI.workspaceEnglish?.()) ? en : de;

  function choose(name) {
    const select = typeof document !== "undefined" ? document.getElementById("commander-select") : null;
    // BUILD can veto a change before it touches the remembered choice or busy UI.
    if (typeof window !== "undefined" && window.dispatchEvent &&
        !window.dispatchEvent(new Event("studio-before-commander-switch", {cancelable: true}))) {
      if (select) select.value = current;
      return;
    }
    try { localStorage.setItem(KEY, name); } catch (error) { /* view setting only */ }
    if (select && typeof StudioUI !== "undefined" && StudioUI.setControlsBusy) {
      StudioUI.setControlsBusy([select], true);
    }
    const target = typeof document !== "undefined" ? (document.getElementById("pool-body") || document.getElementById("data-main")) : null;
    if (target && typeof StudioUI !== "undefined" && StudioUI.createBusyView) {
      const busy = StudioUI.createBusyView({
        title: copy(`Switching to ${shortName(name)} …`, `Wechsle zu ${shortName(name)} …`),
        subtitle: copy("Loading decks and the card pool for this commander.", "Deckdaten und Kartenpool für den neuen Commander werden geöffnet."),
        lines: 2,
        compact: true,
      });
      target.prepend(busy.el);
    }
    const address = new URL(location.href);
    address.searchParams.set("commander", name);
    location.href = address.toString();
  }
  // Fills the select with the commanders the Studio knows; the current one is always listed.
  async function fill(select) {
    let known = [];
    try {
      const response = await fetch("/api/commanders?collection=true");
      if (response.ok) known = await response.json();
    } catch (error) { /* the current commander stays selectable */ }
    if (!known.some((item) => item.name === current)) known.push({ name: current, unknown: true, in_collection: null, has_data: false, source_decks: null, saved_decks: 0 });
    known.sort((a, b) => a.name.localeCompare(b.name));
    const entry = (item) => {
      const option = document.createElement("option");
      option.value = item.name;
      option.selected = item.name === current;
      const decks = item.has_data && item.source_decks !== null ? ` · ${StudioUI.num(item.source_decks, 0)} ${copy(item.source_decks === 1 ? "source deck" : "source decks", item.source_decks === 1 ? "Quelldeck" : "Quelldecks")}` : "";
      option.textContent = (item.has_data ? shortName(item.name) : item.name) + decks + (item.unknown ? copy(" · unknown to the Studio", " · dem Studio unbekannt") : item.in_collection ? "" : copy(" · not in the collection", " · nicht in der Sammlung"));
      option.title = item.name;
      return option;
    };
    const group = (label, items) => {
      const box = document.createElement("optgroup");
      box.label = label;
      box.append(...items.map(entry));
      return box;
    };
    const withData = known.filter((item) => item.has_data || item.name === current);
    const others = known.filter((item) => !item.has_data && item.name !== current);
    select.replaceChildren(group(copy("With decks or source data", "Mit Decks oder Quelldaten"), withData), ...(others.length ? [group(copy("Others in the collection (no data yet)", "Weitere aus der Sammlung (noch ohne Daten)"), others)] : []));
    select.addEventListener("change", () => choose(select.value));
  }
  return { current, shortName, choose, fill, query: "commander=" + encodeURIComponent(current) };
})();
