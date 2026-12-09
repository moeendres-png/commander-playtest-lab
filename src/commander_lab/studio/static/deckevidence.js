"use strict";
// Deck tab "Belege" (#1404): evidence per deck card. One row per card, one column per kind of
// evidence, every cell a counted value of one source with its n/N and the group named in the
// column header. Nothing is added up or rated; unknown stays text ("unbekannt", "keine Zeile"),
// never 0. The Owner's marks play no part in the order or in any figure. The text is set as
// text only (no HTML strings), the table is built with h().
// Rendered by app.js through renderDeckEvidence(body, deps).

// The columns whose text is long and may wrap; the count columns stay on one line.
const EVIDENCE_WRAP = new Set(["edhrec", "playgroup", "fit"]);
const EVIDENCE_COLUMNS_KEY = "studio-evidence-hidden-columns";
// Sort and filter of the open page (kept when app.js redraws the tab, gone on reload).
const evidenceView = { sortKey: "decks_all", descending: false, filter: "" };


const EVIDENCE_NOTE = "Counts are shown separately by source and group. They are never added together and do not produce an overall score.";
const EVIDENCE_ORDER = "fewest source decks first, unknown always last; ties by name";
const EVIDENCE_NOT_FOR_PARTNERS = "not read for partner decks";

function evidenceDisplayColumn(column, commander) {
  const unknownUsage = "unknown (no source deck lists the card)";
  const unknownRole = "unknown (no role)";
  const labels = {
    decks_all: [`Decks for ${commander}`, "Source decks: all", `How many of the source decks for ${commander} in the “all” group play the card (n/N)`, unknownUsage],
    decks_tuned: ["Derived from brackets 4 and 5", "Source decks: tuned", "The “tuned” group is derived from brackets 4 and 5 and overlaps “all” (n/N)", unknownUsage],
    edhrec: [`Page shown in each cell (pages for ${commander})`, "EDHREC share", `Share of decks on a stored EDHREC page for ${commander} (n/N). A cell names “Main page” only for the commander's own page; other pages use the stored page name.`, "no row"],
    shells: [`Count for ${commander}, no denominator`, "Spellbook shells", `Count of combo shells containing the card for ${commander} (color identity and card pool), without a denominator`, "no row"],
    combos: [`Stored combos for ${commander}`, "Combo involvement", `Stored combos for ${commander} that contain the card (n out of all listed combos)`, "no stored combo list"],
    playgroup: [`All multiplayer commanders, not just ${commander}`, "Playgroup: win rate difference", "Observed difference with a 95% interval and n games where the card was cast, across all multiplayer commanders", "no row"],
    topdeck: [`Lists for ${commander}`, "TopDeck tournament lists", `Lists for ${commander} that play the card (n/N, N = lists; very small group)`, "no row"],
    edhtop16: [`Entries for ${commander}`, "EDHTop16", `Play rate for ${commander} in tournament entries (n/N, n derived from rate × N, N = entries)`, "no row"],
    roles: ["Public role tags", "Roles", "Public role tags for the card", unknownRole],
    role_count: ["Role count", "Number of roles", "Count of the card's public roles", unknownRole],
    fit: ["With group baseline", "Fit with your other cards", "Average share of other cards in this deck found in source decks in the selected group that play the card. The card itself, commanders, and basic lands are excluded. The baseline uses all source decks in that group.", "unknown (no source deck in the group plays the card)"],
  };
  if (!Object.hasOwn(labels, column.key)) return column;
  const [short, label, basis, defaultMissing] = labels[column.key];
  const missing = String(column.missing).includes("für Partner-Decks nicht gelesen")
    ? (column.key === "edhrec" ? `no row; signal import ${EVIDENCE_NOT_FOR_PARTNERS}` : EVIDENCE_NOT_FOR_PARTNERS)
    : defaultMissing;
  return { ...column, short, label, basis, missing };
}

const evidenceNumber = (value, digits = 0) => StudioUI.num(value, digits);
const evidencePercent = (share, digits = 1) => `${evidenceNumber(share * 100, digits)} %`;
const evidenceSigned = (value, digits = 1) => `${Number(value) > 0 ? "+" : ""}${evidenceNumber(value, digits)}`;

// The one contract of the order: by the chosen column's own value, unknown ALWAYS last (both
// directions), ties by name, cards that are not applicable (commander, basic lands) at the end.
function evidenceOrder(cards, key, descending) {
  const name = (card) => String(card.name).toLocaleLowerCase("de");
  const valueOf = (card) => {
    if (key === "name") return name(card);
    const cell = card.cells[key];
    return cell === undefined || cell === null ? null : cell.sort;
  };
  const byName = (a, b) => name(a).localeCompare(name(b), "de");
  const applicable = cards.filter((card) => card.applicable);
  const known = applicable.filter((card) => valueOf(card) !== null);
  const unknown = applicable.filter((card) => valueOf(card) === null);
  const other = cards.filter((card) => !card.applicable);
  known.sort((a, b) => {
    const x = valueOf(a);
    const y = valueOf(b);
    const order = typeof x === "string" ? x.localeCompare(y, "de") : x - y;
    return order !== 0 ? (descending ? -order : order) : byName(a, b);
  });
  unknown.sort(byName);
  other.sort((a, b) => (a.zone === "commander" ? 0 : 1) - (b.zone === "commander" ? 0 : 1) || byName(a, b));
  return [...known, ...unknown, ...other];
}

// Where an EDHREC figure comes from: the commander's own page, the signal import, or the stored
// page name as it is (a theme, a bracket history, a rubric: never described further).
function evidencePageText(cell) {
  if (cell.main_page) return "Main page";
  if (cell.origin === "signal") return "Signal import (EDHREC)";
  return `Page: ${String(cell.page)}`;
}

// The text of one cell: [text, flag] where flag says "small number" (shown as a hint).
function evidenceCellText(key, cell) {
  if (cell === null || cell === undefined) return null;
  switch (key) {
    case "decks_all":
    case "decks_tuned":
    case "combos":
      return [`${evidenceNumber(cell.n)} / ${evidenceNumber(cell.of)}`, false];
    case "edhrec": {
      const page = evidencePageText(cell);
      if (cell.note) return [`${cell.note === "Zeile ohne Wert" ? "row without a value" : cell.note}${cell.of ? ` (N = ${evidenceNumber(cell.of)})` : ""}; ${page}`, false];
      const count = cell.n === null || cell.of === null
        ? (cell.of === null ? "denominator unknown" : `numerator unknown, N = ${evidenceNumber(cell.of)}`)
        : `${evidenceNumber(cell.n)} / ${evidenceNumber(cell.of)}`;
      return [`${evidenceNumber(cell.pct, 1)} % (${count}); ${page}`, cell.small_group];
    }
    case "shells":
      return [`${evidenceNumber(cell.count)} shells`, false];
    case "playgroup": {
      const interval = cell.ci_low_pp === null || cell.ci_high_pp === null
        ? "interval unknown"
        : `95 %: ${evidenceSigned(cell.ci_low_pp)} to ${evidenceSigned(cell.ci_high_pp)} pp`;
      const n = cell.n === null ? "n unknown" : `n = ${evidenceNumber(cell.n)}`;
      return [`${evidenceSigned(cell.gap_pp)} pp (${interval}, ${n})`, cell.small_group];
    }
    case "topdeck":
    case "edhtop16": {
      const count = cell.n === null || cell.of === null
        ? (cell.of === null ? "denominator unknown" : `numerator unknown, N = ${evidenceNumber(cell.of)}`)
        : `${evidenceNumber(cell.n)} / ${evidenceNumber(cell.of)}`;
      return [`${count}${cell.derived_numerator ? " (derived from rate)" : ""}`, cell.small_group];
    }
    case "roles":
      return [cell.roles.join(", "), false];
    case "role_count":
      return [evidenceNumber(cell.n), false];
    case "fit": {
      const base = cell.baseline === null ? "baseline unknown" : `baseline ${evidencePercent(cell.baseline)}`;
      if (cell.value === null) return [`no source decks in the group (0 / ${evidenceNumber(cell.of)}); ${base}`, false];
      return [`${evidencePercent(cell.value)} (${base}; ${evidenceNumber(cell.decks)} decks)`, cell.small_group];
    }
    default:
      return null;
  }
}

function evidenceFooterText(key, footer, groups) {
  if (key === "decks_all") return `N = ${evidenceNumber(footer.decks_all.of)}${groups.all.small_group ? " (small group)" : ""}`;
  if (key === "decks_tuned") return footer.decks_tuned.of ? `N = ${evidenceNumber(footer.decks_tuned.of)}${groups.tuned.small_group ? " (small group)" : ""}` : "no decks in this group";
  if (key === "fit") {
    if (footer.fit.baseline === null) return "baseline unknown";
    return `Baseline ${evidencePercent(footer.fit.baseline)} (${evidenceNumber(footer.fit.decks)} source decks, ${evidenceNumber(footer.fit.deck_cards)} cards)`;
  }
  return "";
}

// The plain text of the visible table for the Owner's notes: tab separated, only the shown counts.
function evidenceTextTable(data, columns, cards) {
  const lines = [["Card", ...columns.map((column) => column.label)].join("\t")];
  for (const card of cards) {
    const cells = columns.map((column) => {
      if (!card.applicable) return "not applicable";
      const shown = evidenceCellText(column.key, card.cells[column.key]);
      return shown === null ? column.missing : shown[0] + (shown[1] ? " (small count)" : "");
    });
    lines.push([card.name + (card.quantity > 1 ? ` (${evidenceNumber(card.quantity)}×)` : ""), ...cells].join("\t"));
  }
  lines.push(["Group / baseline", ...columns.map((column) => evidenceFooterText(column.key, data.footer, data.groups))].join("\t"));
  return `${lines.join("\n")}\n\n${EVIDENCE_NOTE}\n`;
}

// The narrow side panel shows only these counted columns until the Owner chooses otherwise; the
// large view shows every column. A choice the Owner ever made (the stored memory) beats both.
const EVIDENCE_COMPACT = ["decks_all", "decks_tuned", "fit"];

// What the Owner switched off (remembered per browser). A column the memory does not know,
// for example a tournament column that appears later, is shown.
function evidenceStoredColumns(all, wide = true) {
  try {
    const raw = StudioUI.recall(EVIDENCE_COLUMNS_KEY, null);
    const parsed = raw === null ? null : JSON.parse(raw);
    if (Array.isArray(parsed)) return new Set(all.filter((key) => !parsed.includes(key)));
  } catch (error) { /* damaged memory: fall back to the default */ }
  return new Set(wide ? all : all.filter((key) => EVIDENCE_COMPACT.includes(key)));
}

// The whole view (controls, table, notes) as nodes. ``wide`` is the modal version: the same data
// and the same sort/filter, a table that fits the page width.
function buildEvidenceView(data, deps, wide) {
  const { h } = deps;
  const displayColumns = data.columns.map((column) => evidenceDisplayColumn(column, data.commander.join(" + ")));
  const allKeys = displayColumns.map((column) => column.key);
  let visible = evidenceStoredColumns(allKeys, wide);
  const view = evidenceView;
  const cohortLabel = deps.cohortName ? deps.cohortName(data.cohort.key) : data.cohort.key;

  const table = h("div", { class: "table-wrap" });
  const status = h("span", { class: "note", role: "status", id: wide ? "evidence-status-wide" : "evidence-status" });
  const copyText = h("textarea", { id: wide ? "evidence-copy-text-wide" : "evidence-copy-text", readonly: true, rows: 6, hidden: true, "aria-label": "Text to copy" });
  const shownColumns = () => displayColumns.filter((column) => visible.has(column.key));
  const shownCards = () => {
    const needle = view.filter.trim().toLocaleLowerCase("de");
    return evidenceOrder(data.cards, view.sortKey, view.descending)
      .filter((card) => !needle || String(card.name).toLocaleLowerCase("de").includes(needle));
  };

  const sortButton = (key, label) => {
    const active = view.sortKey === key;
    return h("button", {
      type: "button", class: "ghost small sortbtn", "data-sort": key,
      title: "Sort by this column; unknown values always appear last",
      onclick: () => {
        if (view.sortKey === key) view.descending = !view.descending;
        else { view.sortKey = key; view.descending = false; }
        draw();
      },
    }, label + (active ? (view.descending ? " ↓" : " ↑") : ""));
  };
  const groupNote = (size, small) => (size ? `N = ${evidenceNumber(size)}${small ? ", small group (under 30)" : ""}` : "no decks in this group");
  const headerNote = (column) => {
    const parts = [column.short];
    if (column.key === "decks_all") parts.push(groupNote(data.groups.all.decks, data.groups.all.small_group));
    if (column.key === "decks_tuned") parts.push(groupNote(data.groups.tuned.decks, data.groups.tuned.small_group));
    if (column.of && column.of.length) parts.push(`N = ${column.of.map((size) => evidenceNumber(size)).join(" / ")}${column.of.some((size) => size < data.small_group_below) ? ", very small group" : ""}`);
    if (column.key === "fit") parts.push(`Group “${cohortLabel}“ (${groupNote(data.cohort.decks, data.cohort.small_group)})`);
    return parts.join(" · ");
  };

  const cellNode = (column, card) => {
    const shown = evidenceCellText(column.key, card.cells[column.key]);
    if (shown === null) return h("td", { class: "muted" }, column.missing);
    return h("td", { class: column.key === "roles" ? "" : (EVIDENCE_WRAP.has(column.key) ? "num" : "num nowrap") }, shown[0], shown[1] ? [" ", h("span", { class: "pill warn", title: "Small count (under 30): interpret with caution" }, "small")] : "");
  };

  function draw() {
    const columns = shownColumns();
    const cards = shownCards();
    const rows = cards.map((card) => h("tr", { class: card.applicable ? "" : "na" },
      h("td", { class: "nm", onclick: () => deps.open(card.card_id) },
        card.name + (card.quantity > 1 ? ` (${evidenceNumber(card.quantity)}×)` : "")),
      card.applicable
        ? columns.map((column) => cellNode(column, card))
        : h("td", { class: "muted", colspan: Math.max(columns.length, 1) }, `not applicable (${card.reason === "Standardland" ? "basic land" : card.reason})`)));
    table.replaceChildren(h("table", { class: "evidence-table", id: wide ? "evidence-table-wide" : "evidence-table" },
      h("thead", {}, h("tr", {},
        h("th", { scope: "col", "aria-sort": view.sortKey === "name" ? (view.descending ? "descending" : "ascending") : "none" }, sortButton("name", "Card")),
        columns.map((column) => h("th", {
          scope: "col", class: column.key === "roles" ? "" : "num", title: headerNote(column),
          "aria-sort": view.sortKey === column.key ? (view.descending ? "descending" : "ascending") : "none",
        }, sortButton(column.key, column.label), h("div", { class: "basis" }, headerNote(column)))))),
      h("tbody", {}, rows),
      h("tfoot", {}, h("tr", {},
        h("td", {}, h("b", {}, "Group / baseline")),
        columns.map((column) => h("td", { class: "num" }, evidenceFooterText(column.key, data.footer, data.groups)))))));
    status.textContent = `${evidenceNumber(cards.length)} of ${evidenceNumber(data.cards.length)} rows`;
  }

  const columnBoxes = displayColumns.map((column) => h("label", { class: "evidence-col" },
    h("input", {
      type: "checkbox", "data-column": column.key, checked: visible.has(column.key),
      onchange: (event) => {
        if (event.target.checked) visible.add(column.key); else visible.delete(column.key);
        StudioUI.remember(EVIDENCE_COLUMNS_KEY, JSON.stringify(allKeys.filter((key) => !visible.has(key))));
        draw();
      },
    }), " ", column.label));
  const filter = h("input", {
    type: "search", id: wide ? "evidence-filter-wide" : "evidence-filter", value: view.filter, placeholder: "Filter by card name", "aria-label": "Filter by card name",
    oninput: (event) => { view.filter = event.target.value; draw(); },
  });
  const copy = h("button", {
    type: "button", id: wide ? "evidence-copy-wide" : "evidence-copy",
    onclick: async () => {
      const text = evidenceTextTable(data, shownColumns(), shownCards());
      copyText.value = text;
      try {
        await navigator.clipboard.writeText(text);
        copyText.hidden = true;
        StudioUI.toast("Table copied as text.");
      } catch (error) {
        copyText.hidden = false;
        copyText.select();
        StudioUI.toast("Could not copy. Select the text below the table to copy it manually.", "error");
      }
    },
  }, "Copy as text");

  const thin = data.thinnest;
  const thinList = thin.cards.length
    ? thin.cards.map((card) => `${card.name} ${evidenceNumber(card.n)} / ${evidenceNumber(card.of)}`).join(" · ")
    : "no card with a known count";
  draw();
  return [
    h("h3", {}, "Evidence by deck card"),
    h("p", { class: "note" }, `Commander: ${data.commander.join(" + ")}. Each cell reports a count from one source with numerator and denominator. The column heading names the group. Sort order: ${EVIDENCE_ORDER}.`),
    h("div", { class: "evidence-controls" },
      h("details", { class: "evidence-columns" }, h("summary", {}, "Choose columns"), h("div", { class: "evidence-col-list" }, columnBoxes)),
      h("div", { class: "evidence-actions" }, filter, copy, status,
        wide ? null : h("button", { type: "button", id: "evidence-wide", onclick: () => deps.openWide(data) }, "Expand view"))),
    table,
    copyText,
    h("p", { class: "note", id: wide ? "evidence-note-wide" : "evidence-note" }, EVIDENCE_NOTE),
    h("p", { class: "note", id: wide ? "evidence-thin-wide" : "evidence-thin" },
      `Smallest samples (fewest source decks in “all”, n / N): ${thinList}.`
      + (thin.unknown ? ` Another ${evidenceNumber(thin.unknown)} of ${evidenceNumber(thin.applicable)} cards have no reported value (no source deck lists them): unknown, not zero.` : "")),
    h("details", { class: "evidence-explain" }, h("summary", {}, "What the columns count"),
      h("ul", { class: "note" }, displayColumns.map((column) => h("li", {}, h("b", {}, `${column.label}: `), column.basis)))),
  ];
}

// deps: { h, api, entries, fail, open(card_id), token(), isCurrent(token), cohort, cohortName }
async function renderDeckEvidence(body, deps) {
  const { h } = deps;
  const box = h("div", { id: "deck-evidence" }, h("p", { class: "muted" }, "Calculating …"));
  body.append(box);
  const token = deps.token();
  let data;
  try {
    data = await deps.api("/api/deck-evidence", "POST", { cards: deps.entries(), cohort: deps.cohort || "all" });
  } catch (error) {
    if (!deps.isCurrent(token)) return;
    box.replaceChildren(h("p", { class: "warn" }, "Could not calculate the evidence."));
    deps.fail(error);
    return;
  }
  if (!deps.isCurrent(token)) return;
  // The same table in the wide dialog (the side panel is narrow), as the overview does.
  const openWide = (payload) => {
    const modal = document.getElementById("modal");
    const modalBox = document.getElementById("modal-box");
    if (!modal || !modalBox) return;
    modalBox.className = "plain wide";
    modalBox.replaceChildren(
      ...buildEvidenceView(payload, { ...deps, openWide: null }, true),
      h("div", { class: "actions" }, h("button", { type: "button", onclick: () => { modal.hidden = true; } }, "Close")));
    modal.hidden = false;
  };
  box.replaceChildren(...buildEvidenceView(data, { ...deps, openWide }, false));
}
