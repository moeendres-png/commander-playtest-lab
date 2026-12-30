"use strict";
// Browser-local display preference. The four workspace entry points and read-only theme page share this setting.
const StudioLocale = (() => {
  const KEY = "studio.workspace.language";
  const valid = value => value === "en" || value === "de";
  const root = document.documentElement;
  let language = "en";
  try {
    const saved = localStorage.getItem(KEY);
    if (valid(saved)) language = saved;
    // a friend at the table has never been asked, nor has the host of a table on its own:
    // take the language of the device
    else if ((root.dataset?.guest === "1" || root.dataset?.playOnly === "1") && String(navigator.language).toLowerCase().startsWith("de")) language = "de";
  } catch (error) { /* storage disabled: keep English */ }
  root.lang = language;

  const text = (english, german) => language === "de" ? german : english;
  const ATTRIBUTES = ["title", "aria-label", "placeholder", "data-title", "alt", "aria-description"];
  const alternates = ["text", "prefix", "suffix", ...ATTRIBUTES]
    .map(name => `[data-de-${name}]`).join(",");
  function edgeText(node, value) {
    if (node?.nodeType !== 3 || !node.data.trim()) return;
    node.data = value;
  }
  function applyStatic(scope = document) {
    if (language !== "de") return;
    for (const element of scope.querySelectorAll(alternates)) {
      for (const attr of ATTRIBUTES) {
        const value = element.getAttribute("data-de-" + attr);
        if (value !== null) element.setAttribute(attr, value);
      }
      const nodeText = element.getAttribute("data-de-text");
      if (nodeText !== null && element.childElementCount === 0) element.textContent = nodeText;
      const prefix = element.getAttribute("data-de-prefix");
      if (prefix !== null) edgeText(element.firstChild, prefix);
      const suffix = element.getAttribute("data-de-suffix");
      if (suffix !== null) edgeText(element.lastChild, suffix);
    }
  }
  document.addEventListener("DOMContentLoaded", () => applyStatic(), { once: true });

  function selectLanguage(next) {
    if (!valid(next) || next === language) return null;
    const detail = { message: "" };
    const event = new CustomEvent("studio-workspace-language-change", { cancelable: true, detail });
    if (!document.dispatchEvent(event)) {
      return detail.message || text("Save or close the current edit before changing language.", "Speichere oder schließe die aktuelle Bearbeitung, bevor du die Sprache wechselst.");
    }
    try {
      localStorage.setItem(KEY, next);
    } catch (error) {
      return text("Could not save your language preference in this browser.", "Die Spracheinstellung konnte in diesem Browser nicht gespeichert werden.");
    }
    location.reload();
    return null;
  }

  return Object.freeze({ language, text, applyStatic, selectLanguage });
})();
