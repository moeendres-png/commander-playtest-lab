"use strict";
// Side rail of the PLAY page (#1933): the stack as a numbered LIFO list with a seat-colour edge, and the
// Stack / Log tab choice. Display only: the order and the controller are the engine's; nothing is merged
// or reordered here (consecutive identical triggers stay separate rows).

const StudioStackRail = (() => {
  const EXPAND_THRESHOLD = 8;

  function edgeClass(controllerSeat) {
    return Number.isInteger(controllerSeat) && controllerSeat >= 0 && controllerSeat <= 5 ? `edge-s${controllerSeat}` : "edge-none";
  }

  function needsExpand(rail) {
    return Array.isArray(rail) && rail.length >= EXPAND_THRESHOLD;
  }

  function controllerChip(item) {
    if (!item || !item.controllerLabel) return null;
    const seat = item.controllerSeat;
    const seatClass = Number.isInteger(seat) && seat >= 0 && seat <= 5 ? `s${seat}` : "muted";
    return { seat: Number.isInteger(seat) ? seat : null, label: String(item.controllerLabel), seatClass };
  }

  // rail: items as built by StudioPlayP1a.buildStackRail (index 0 is the top, it resolves first).
  function rows(rail) {
    return (Array.isArray(rail) ? rail : []).map((item, index) => ({
      item,
      order: index + 1,
      isTop: index === 0,
      edgeClass: edgeClass(item && item.controllerSeat),
    }));
  }

  // An empty stack shows the log; a stack with items shows the stack unless the user picked the log.
  function chooseTab(stackCount, userTab) {
    if (userTab === "log" && stackCount > 0) return "log";
    if (userTab === "stack") return "stack";
    return stackCount > 0 ? "stack" : "log";
  }

  // DOM: show one pane and mark its tab (aria-selected, roving tabindex)
  function applyTab(tab) {
    if (typeof document === "undefined") return;
    for (const name of ["stack", "log"]) {
      const button = document.getElementById(`side-tab-${name}`);
      const pane = document.getElementById(`side-pane-${name}`);
      if (!button || !pane) continue;
      const on = name === tab;
      button.setAttribute("aria-selected", on ? "true" : "false");
      button.tabIndex = on ? 0 : -1;
      pane.hidden = !on;
    }
  }
  function mountTabs(onPick) {
    if (typeof document === "undefined") return;
    const names = ["stack", "log"];
    for (const name of names) {
      const button = document.getElementById(`side-tab-${name}`);
      if (!button) continue;
      button.addEventListener("click", () => { applyTab(name); onPick(name); });
      button.addEventListener("keydown", (event) => {
        if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
        const other = name === "stack" ? "log" : "stack";
        event.preventDefault();
        applyTab(other);
        const next = document.getElementById(`side-tab-${other}`);
        if (next) next.focus();
        onPick(other);
      });
    }
  }

  return { EXPAND_THRESHOLD, edgeClass, needsExpand, controllerChip, rows, chooseTab, applyTab, mountTabs };
})();
if (typeof globalThis !== "undefined") globalThis.StudioStackRail = StudioStackRail;
if (typeof module !== "undefined") module.exports = StudioStackRail;
