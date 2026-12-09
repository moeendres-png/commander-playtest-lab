"use strict";

const exportformatsGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
// Text export of a deck list with the commander zone marked (#1404). Same output as the server
// route /api/revisions/{id}/export?format=...: commander zone first, then names in code-point
// order, equal names summed, names exactly as the store holds them. No amounts of money, no
// ratings. Opened from the export dialog by app.js.

const EXPORT_TEXT_FORMATS = [
  { id: "moxfield", label: (exportformatsGerman ? "Moxfield / Archidekt (Block Commander und Deck)" : "Moxfield / Archidekt (Commander and Deck sections)") },
  { id: "plain", label: (exportformatsGerman ? "Einfach (Commander zuerst, eine Karte je Zeile)" : "Plain text (commander first, one card per line)") },
];

// Code-point order like Python's sorted(): the JS operators compare UTF-16 units, which puts
// characters above U+FFFF (surrogates) before U+E000 to U+FFFF.
function exportFormatCompare(a, b) {
  const left = Array.from(a);
  const right = Array.from(b);
  for (let i = 0; i < left.length && i < right.length; i += 1) {
    const diff = left[i].codePointAt(0) - right[i].codePointAt(0);
    if (diff !== 0) return diff;
  }
  return left.length - right.length;
}
function exportFormatLines(zone) {
  const sums = new Map();
  for (const item of zone) sums.set(item.name, (sums.get(item.name) || 0) + item.quantity);
  return [...sums.entries()].sort((a, b) => exportFormatCompare(a[0], b[0])).map(([name, quantity]) => `${quantity} ${name}`);
}
function exportFormatPrimerLines(primer) {
  const clean = String(primer || "").replace(/\r\n/g, "\n").replace(/\r/g, "\n").trim();
  if (!clean) return [];
  const out = ["// Primer:"];
  for (const line of clean.split("\n")) {
    const stripped = line.replace(/\s+$/g, "");
    out.push(stripped ? `// ${stripped}` : "//");
  }
  out.push("");
  return out;
}
// commanders, main: arrays of { name, quantity }
function exportFormatText(format, commanders, main, primer = "") {
  const header = exportFormatPrimerLines(primer);
  const commander = exportFormatLines(commanders);
  const deck = exportFormatLines(main);
  if (format === "plain") return [...header, ...commander, ...deck].join("\n") + "\n";
  return [...header, "Commander", ...commander, "", "Deck", ...deck].join("\n") + "\n";
}
function exportFormatDraft(state) {
  const commanders = (state.commanderIds || []).map((id) => state.byId.get(id)).filter(Boolean).map((card) => ({ name: card.name, quantity: 1 }));
  const main = [...state.list.entries()].map(([id, quantity]) => ({ card: state.byId.get(id), quantity })).filter((item) => item.card).map((item) => ({ name: item.card.name, quantity: item.quantity }));
  return { commanders, main };
}
async function exportFormatCopy(text, deps, area) {
  try { await navigator.clipboard.writeText(text); area.hidden = true; deps.toast((exportformatsGerman ? "Text kopiert." : "Copied text.")); } catch (error) {
    area.value = text; area.hidden = false; area.select(); deps.toast((exportformatsGerman ? "Kopieren nicht erlaubt: der Text steht unten zum Markieren." : "Clipboard access was denied. Select and copy the text below."), "error");
  }
}
// deps: { h, state, toast, download(filename, content, mime), slug }
function exportFormatsSection(deps) {
  const { h, state } = deps;
  const select = h("select", { id: "export-format", name: "export-format", "aria-label": (exportformatsGerman ? "Textformat" : "Text format") },
    EXPORT_TEXT_FORMATS.map((format) => h("option", { value: format.id }, format.label)));
  const includePrimer = h("input", { id: "export-include-primer", type: "checkbox" });
  const area = h("textarea", { id: "export-copy-text", readonly: true, hidden: true, "aria-label": (exportformatsGerman ? "Exporttext" : "Export text") });
  const draftText = () => {
    const draft = exportFormatDraft(state);
    return exportFormatText(select.value, draft.commanders, draft.main, includePrimer.checked ? (state.primerText || "") : "");
  };
  const savedText = async () => {
    const qs = `format=${encodeURIComponent(select.value)}${includePrimer.checked ? "&include_primer=true" : ""}`;
    const response = await fetch(`/api/revisions/${encodeURIComponent(state.baseRevision)}/export?${qs}`);
    if (!response.ok) throw new Error(`export ${response.status}`);
    return response.text();
  };
  const run = (source, action) => async () => {
    try {
      const text = await source();
      if (action === "copy") await exportFormatCopy(text, deps, area);
      else deps.download(`${deps.slug}-${select.value}.txt`, text, "text/plain;charset=utf-8");
    } catch (error) { deps.toast((exportformatsGerman ? "Export nicht möglich." : "Could not export the deck."), "error"); }
  };
  const group = (title, source, id) => h("div", { class: "actions" }, h("span", { class: "note" }, title),
    h("button", { type: "button", id: `${id}-copy`, onclick: run(source, "copy") }, (exportformatsGerman ? "In die Zwischenablage kopieren" : "Copy to clipboard")),
    h("button", { type: "button", id: `${id}-download`, onclick: run(source, "download") }, (exportformatsGerman ? "Als Textdatei laden" : "Download text file")));
  const nodes = [
    h("h3", {}, (exportformatsGerman ? "Textformat" : "Text format")),
    h("label", {}, "Format: ", select),
    h("label", {}, includePrimer, (exportformatsGerman ? " Primer als Kommentarblock (//) voranstellen" : " Include the primer as a comment block (//)")),
  ];
  if (state.dirty || !state.baseRevision) nodes.push(group((exportformatsGerman ? "Entwurf (nicht gespeichert)" : "Unsaved draft"), async () => draftText(), "export-draft"));
  if (state.baseRevision) nodes.push(group(state.dirty ? (exportformatsGerman ? "Zuletzt gespeicherter Stand" : "Last saved revision") : (exportformatsGerman ? "Gespeicherter Stand" : "Saved revision"), savedText, "export-saved"));
  nodes.push(area);
  return nodes;
}
if (typeof module !== "undefined") module.exports = { exportFormatText, exportFormatCompare, exportFormatPrimerLines };
