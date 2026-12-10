"use strict";
// Deckbau page chrome that needs no data: the remembered open/closed state of the filter sections.
// Only a view setting is stored in this browser (nothing goes outward); the filters themselves are the page's.

const StudioDeckbauUx = (() => {
  const KEY = "studio.builder.filter-sections";

  function readOpen(ui) {
    try { return JSON.parse(ui.recall(KEY, "null")); } catch (error) { return null; }
  }

  // Restore each section by its stable key, independent of the visible summary. Existing
  // BUILD keys are the old German summary strings so saved preferences survive localization.
  function rememberSections(sections, ui) {
    const list = [...sections];
    const saved = readOpen(ui);
    const name = (el) => el.dataset?.filterSection || el.querySelector("summary")?.textContent.trim() || "";
    if (saved && typeof saved === "object") {
      for (const el of list) if (name(el) in saved) el.open = Boolean(saved[name(el)]);
    }
    for (const el of list) {
      el.addEventListener("toggle", () => {
        const now = {};
        for (const other of list) now[name(other)] = other.open;
        ui.remember(KEY, JSON.stringify(now));
      });
    }
  }

  return { KEY, rememberSections };
})();

if (typeof module !== "undefined") module.exports = StudioDeckbauUx;
