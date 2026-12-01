"use strict";
// Live deck import legality preview and fixable error rows (#1919).
// Calls /api/decks/import-preview; renders explicit Commander/Partner/Companion
// fields, mana curve, and per-card fixable error rows without a client-side rules engine.

function removeCardFromDeckText(text, cardName) {
  if (!cardName) return text;
  const target = cardName.trim().toLowerCase();
  return String(text || "")
    .split(/\r?\n/)
    .filter((line) => {
      const cleaned = line.replace(/^\s*(?:SB:\s*)?(?:\d+\s*x?\s+)?/i, "").trim().toLowerCase();
      return cleaned !== target;
    })
    .join("\n");
}

function renderImportPreview(h, preview, onFixCard) {
  if (!preview) return h("div", {});
  const rows = Array.isArray(preview.fixable_rows) ? preview.fixable_rows : [];
  const curve = preview.mana_curve || {};
  const curveText = Object.entries(curve)
    .map(([mv, count]) => `MV ${mv}: ${count}`)
    .join(" · ");
  const errorList = rows.length
    ? h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Klasse"), h("th", {}, "Karte"), h("th", {}, "Grund"), h("th", {}, ""))),
      h("tbody", {}, rows.map((row) => {
        const fixBtn = row.fix_action === "remove" && row.card_name && typeof onFixCard === "function"
          ? h("button", { type: "button", class: "small", onclick: () => onFixCard(row) }, "Entfernen")
          : null;
        return h("tr", {},
          h("td", {}, row.error_class || "–"),
          h("td", {}, row.card_name || "–"),
          h("td", {}, row.reason || "–"),
          h("td", {}, fixBtn));
      }))))
    : h("p", { class: "muted" }, "Keine Fehlerzeilen gefunden.");
  return h("div", { class: "import-preview-box" },
    h("div", {}, `${preview.status || "UNKNOWN"}: ${preview.headline || ""} (${preview.total_cards || 0}/${preview.expected_cards || 100} Karten)`),
    h("div", { class: "muted" }, `Commander: ${preview.commander || "–"} · Partner: ${preview.partner || "–"} · Companion: ${preview.companion || "–"}`),
    h("div", { class: "muted" }, curveText),
    errorList);
}

const StudioImportLegality = {
  removeCardFromDeckText,
  renderImportPreview,
};

if (typeof module !== "undefined") {
  module.exports = StudioImportLegality;
}
