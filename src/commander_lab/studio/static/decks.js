"use strict";

const $ = (id) => document.getElementById(id);
const h = StudioUI.h;
const api = StudioUI.api;
// replaceChildren passes null straight to the DOM (it would show the text "null"): StudioUI.kids drops empty children.
const kids = StudioUI.kids;
const PENDING_TOAST_KEY = "studio.pendingToast";
const SECTION_LABELS = {
  commander: "Commander",
  main: "Main deck",
  mainboard: "Main deck",
  sideboard: "Sideboard",
  maybeboard: "Maybeboard",
  companion: "Companion",
};

function deckBrowserError(error) {
  // Keep the API's existing German messages unchanged for other callers.
  if (error?.status === 409) return "The deck was copied at the same time elsewhere. Try again.";
  if (error?.status === 503) return "The Studio store is busy. Try again.";
  if (error?.detail === "Keine bekannten Karten im Quelldeck gefunden.") {
    return "No recognized cards were found in the source deck.";
  }
  return StudioUI.englishError(error);
}

function rememberPendingToast(message) {
  try {
    sessionStorage.setItem(PENDING_TOAST_KEY, message);
  } catch (error) {
    /* private mode: no session storage */
  }
}

function buildCopyToast(copied, nextStep) {
  const unresolvedCount = (copied.unresolved_cards || []).reduce(
    (acc, entry) => acc + (entry.quantity || 1),
    0
  );
  const parts = [
    `Created “${copied.name}” (${StudioUI.num(copied.copied_total_cards, 0)}/${StudioUI.num(copied.source_total_cards, 0)} cards copied).`,
  ];
  if (copied.unowned_cards > 0) {
    parts.push(`${StudioUI.num(copied.unowned_cards, 0)} not in your collection (still marked as missing).`);
  }
  if (unresolvedCount > 0) {
    parts.push(`${StudioUI.num(unresolvedCount, 0)} cards could not be matched in the catalog.`);
  }
  parts.push(nextStep);
  return parts.join(" ");
}

const state = {
  commander: "",
  q: "",
  origin: "source",
  cohort: "all",
  label: "",
  mustIn: [],
  mustOut: [],
  includeUnowned: false,
  data: null,
};

function parseCardList(raw) {
  return (raw || "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function closeModal() {
  $("modal").hidden = true;
}

async function openDeckDetail(item) {
  const box = $("modal-box");
  box.className = "plain";
  box.replaceChildren(h("h2", {}, item.name), StudioUI.loading("Loading deck list …"));
  $("modal").hidden = false;
  try {
    const detail = await api(`/api/deck-browser/${encodeURIComponent(item.id)}`);
    const cards = detail.cards || [];
    const inColl = cards.filter((c) => c.in_collection).reduce((acc, c) => acc + (c.quantity || 1), 0);
    const total = cards.reduce((acc, c) => acc + (c.quantity || 1), 0);
    const tbl = h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {},
        h("th", {}, "Section"),
        h("th", { class: "num" }, "Quantity"),
        h("th", {}, "Card"),
        h("th", {}, "Collection"))),
      h("tbody", {}, cards.map((c) => h("tr", {},
        h("td", {}, Object.hasOwn(SECTION_LABELS, c.section) ? SECTION_LABELS[c.section] : c.section),
        h("td", { class: "num" }, StudioUI.num(c.quantity, 0)),
        h("td", {}, c.name),
        h("td", {}, c.in_collection ? `${StudioUI.num(c.available, 0)} available / ${StudioUI.num(c.owned, 0)} owned` : h("span", { class: "muted" }, "not in your collection")))))));

    let copiedDeck = null;
    const statusNote = h("p", { class: "note", id: "deck-detail-action-status", hidden: true });
    const copyBtn = h("button", {
      type: "button",
      id: "deck-detail-copy-builder",
      class: "primary",
    }, "Open a copy in the deck builder");
    const playBtn = h("button", {
      type: "button",
      id: "deck-detail-start-game",
    }, "Start a game with this deck");
    const closeBtn = h("button", { type: "button", onclick: closeModal }, "Close");

    const setBusy = (busy) => {
      copyBtn.disabled = busy;
      playBtn.disabled = busy;
    };

    const ensureCopy = async () => {
      if (copiedDeck) return copiedDeck;
      copiedDeck = await api("/api/deck-browser/copy", "POST", { item_id: detail.id });
      return copiedDeck;
    };

    copyBtn.addEventListener("click", async () => {
      setBusy(true);
      try {
        const copied = await ensureCopy();
        if (copied.commander_in_collection && copied.commanders && copied.commanders.length) {
          const msg = buildCopyToast(
            copied,
            "Opened in the deck builder: review the deck list, check missing cards, or start a game."
          );
          rememberPendingToast(msg);
          StudioUI.toast(msg);
          location.href = `index.html?commander=${encodeURIComponent(copied.commanders[0])}&deck=${encodeURIComponent(copied.deck_id)}&branch=${encodeURIComponent(copied.branch || "main")}`;
          return;
        }
        const msg = buildCopyToast(
          copied,
          "The commander is not in your collection, but you can still start a game with this deck."
        );
        statusNote.textContent = msg;
        statusNote.hidden = false;
        StudioUI.toast(msg);
      } catch (error) {
        StudioUI.toast("Could not create a copy: " + deckBrowserError(error), "error");
      } finally {
        setBusy(false);
      }
    });

    playBtn.addEventListener("click", async () => {
      setBusy(true);
      try {
        let revisionId = detail.origin === "saved" ? detail.revision_id : "";
        let msg = "";
        if (revisionId) {
          msg = `Selected “${detail.name}” for seat 1. Check the opponents and seed before starting the game.`;
        } else {
          const copied = await ensureCopy();
          revisionId = copied.revision_id;
          msg = buildCopyToast(
            copied,
            "Selected for seat 1. Check the opponents and seed before starting the game."
          );
        }
        rememberPendingToast(msg);
        StudioUI.toast(msg);
        location.href = `partie.html?neu=1&revision=${encodeURIComponent(revisionId)}`;
      } catch (error) {
        StudioUI.toast("Could not set up the game: " + deckBrowserError(error), "error");
      } finally {
        setBusy(false);
      }
    });

    box.replaceChildren(...kids(
      h("h2", {}, detail.name),
      h("p", { class: "note" },
        `Read-only view (${detail.origin === "saved" ? "Saved Studio deck" : `Source deck · ${detail.platform || "Corpus"}`})` +
        ` · ${StudioUI.num(inColl, 0)} of ${StudioUI.num(total, 0)} cards in your collection.`),
      detail.url ? h("p", {}, h("a", { href: detail.url, target: "_blank", rel: "noopener" }, "Open source link ↗")) : null,
      statusNote,
      tbl,
      h("div", { class: "actions" }, copyBtn, playBtn, closeBtn)
    ));
  } catch (error) {
    box.replaceChildren(
      h("h2", {}, item.name),
      h("p", { class: "muted" }, "Could not load the deck list: " + deckBrowserError(error)),
      h("div", { class: "actions" }, h("button", { type: "button", onclick: closeModal }, "Close"))
    );
  }
}

function renderBrowser() {
  const data = state.data;
  if (!data) return;
  const total = data.total_decks || 0;
  const small = Boolean(data.small_sample);
  const counts = data.origin_counts || {};
  const originBreakdown = counts.source && counts.saved
    ? `${StudioUI.num(counts.source, 0)} source deck${counts.source === 1 ? "" : "s"} + ${StudioUI.num(counts.saved, 0)} saved Studio deck${counts.saved === 1 ? "" : "s"}`
    : "";
  const activeFilters = [];
  if (state.commander) activeFilters.push(`Commander: ${state.commander}`);
  if (state.origin !== "all") activeFilters.push(`Origin: ${state.origin === "saved" ? "Studio" : "Source decks"}`);
  if (state.cohort !== "all") {
    const cohort = $("db-cohort").selectedOptions?.[0];
    activeFilters.push(`Cohort: ${cohort ? cohort.textContent : state.cohort}`);
  }
  if (state.label) activeFilters.push(`Label/tag: ${state.label}`);
  if (state.mustIn.length) activeFilters.push(`Contains: ${state.mustIn.join(", ")}`);
  if (state.mustOut.length) activeFilters.push(`Excludes: ${state.mustOut.join(", ")}`);

  $("db-summary").replaceChildren(...kids(
    h("b", {}, `${StudioUI.num(total, 0)} decks match these filters`),
    originBreakdown ? ` (= ${originBreakdown})` : null,
    activeFilters.length ? ` · Filter: ${activeFilters.join(" · ")}` : " · all matching decks",
    " ",
    small ? h("span", { class: "pill low" }, `Small sample (< ${StudioUI.num(data.small_denominator || 30, 0)} decks)`) : null
  ));

  const decksBox = $("db-decks");
  const decks = data.decks || [];
  if (!decks.length) {
    decksBox.replaceChildren(h("p", { class: "muted" }, "No decks match these filters."));
  } else {
    const tbl = h("div", { class: "table-wrap" }, h("table", { id: "deck-browser-table" },
      h("thead", {}, h("tr", {},
        h("th", {}, "Deck / ID"),
        h("th", {}, "Commander"),
        h("th", {}, "Origin / platform"),
        h("th", {}, "Cohort / bracket"),
        h("th", {}, "Labels / tags"),
        h("th", { class: "num" }, "Cards"),
        h("th", {}, "Date"),
        h("th", {}, ""))),
      h("tbody", {}, decks.map((d) => h("tr", {},
        h("td", { class: "name", onclick: () => openDeckDetail(d) }, d.name),
        h("td", {}, d.commander || "–"),
        h("td", {}, d.origin === "saved" ? "Saved (Studio)" : (d.platform || "Source deck")),
        h("td", {}, d.bracket || d.cohort || "–"),
        h("td", {}, (d.labels || []).length ? d.labels.slice(0, 4).join(", ") : "–"),
        h("td", { class: "num" }, d.cards === null || d.cards === undefined ? "–" : StudioUI.num(d.cards, 0)),
        h("td", {}, d.deck_date || "–"),
        h("td", {}, h("button", { type: "button", class: "small", onclick: () => openDeckDetail(d) }, "View")))))));
    decksBox.replaceChildren(
      h("h3", {}, `Filtered decks (showing ${StudioUI.num(decks.length, 0)} of ${StudioUI.num(total, 0)})`),
      tbl
    );
  }

  const coBox = $("db-cooccurrence");
  const coRows = data.cooccurrence || [];
  if (!total) {
    coBox.replaceChildren(
      h("h3", {}, "Card co-occurrence in matching decks"),
      h("p", { class: "muted" }, "No matching decks (denominator: 0).")
    );
    return;
  }
  const coTable = coRows.length
    ? h("div", { class: "table-wrap" }, h("table", { id: "deck-browser-cooccurrence" },
        h("thead", {}, h("tr", {},
          h("th", {}, "Card (excluding basic lands)"),
          h("th", { class: "num" }, "Decks (n/N)"),
          h("th", { class: "num" }, "Share"),
          h("th", {}, "Collection"),
          h("th", {}, ""))),
        h("tbody", {}, coRows.map((row) => h("tr", { class: small ? "low" : "" },
          h("td", {}, row.name),
          h("td", { class: "num" }, `${StudioUI.num(row.decks, 0)}/${StudioUI.num(row.of, 0)}`),
          h("td", { class: "num" }, `${StudioUI.num(100 * row.share, 1)} %`),
          h("td", {}, row.in_collection ? `${StudioUI.num(row.available, 0)} available / ${StudioUI.num(row.owned, 0)}` : h("span", { class: "muted" }, "not in your collection")),
          h("td", {},
            h("button", {
              type: "button",
              class: "small",
              title: "Filter to decks containing this card",
              onclick: () => {
                if (!state.mustIn.includes(row.name)) {
                  state.mustIn.push(row.name);
                  $("db-must-in").value = state.mustIn.join(", ");
                  loadBrowser();
                }
              },
            }, "+ Filter")))))))
    : h("p", { class: "muted" }, "No additional cards in these matching decks.");

  coBox.replaceChildren(...kids(
    h("h3", {}, `Card co-occurrence (denominator: ${StudioUI.num(total, 0)} decks)`),
    originBreakdown ? h("p", { class: "note" }, `${StudioUI.num(total, 0)} decks = ${originBreakdown}. Both groups are included here. Select “Source decks only” to isolate the corpus.`) : null,
    small ? h("p", { class: "pill low" }, `Small sample: only ${StudioUI.num(total, 0)} matching decks (< ${StudioUI.num(data.small_denominator || 30, 0)}).`) : null,
    h("p", { class: "note" }, "Counts only for the current filters: how many matching decks contain each card (n of N and percentage). Select “+ Filter” to keep only decks containing that card."),
    coTable
  ));
}

async function loadBrowser() {
  state.q = $("db-q").value.trim();
  state.origin = $("db-origin").value;
  state.cohort = $("db-cohort").value;
  state.label = $("db-label").value.trim();
  state.mustIn = parseCardList($("db-must-in").value);
  state.mustOut = parseCardList($("db-must-out").value);
  state.includeUnowned = $("db-unowned").checked;

  const params = new URLSearchParams();
  if (state.commander) params.set("commander", state.commander);
  if (state.q) params.set("q", state.q);
  params.set("origin", state.origin);
  params.set("cohort", state.cohort);
  if (state.label) params.set("label", state.label);
  for (const card of state.mustIn) params.append("must_contain", card);
  for (const card of state.mustOut) params.append("must_not_contain", card);
  if (state.includeUnowned) params.set("include_unowned", "true");

  $("db-decks").replaceChildren(StudioUI.loading("Filtering decks …"));
  try {
    state.data = await api("/api/deck-browser?" + params.toString());
    renderBrowser();
  } catch (error) {
    $("db-decks").replaceChildren(h("p", { class: "muted" }, "Could not load the Deck Browser: " + deckBrowserError(error)));
  }
}

async function start() {
  await StudioCommander.fill($("commander-select"));
  state.commander = StudioCommander.current || "";
  StudioUI.dataState($("data-state"), state.commander);
  const urlParams = new URLSearchParams(location.search);
  if (urlParams.get("q")) $("db-q").value = urlParams.get("q");
  if (urlParams.get("origin")) $("db-origin").value = urlParams.get("origin");
  if (urlParams.get("cohort")) $("db-cohort").value = urlParams.get("cohort");
  if (urlParams.get("label")) $("db-label").value = urlParams.get("label");
  const mustIn = urlParams.getAll("must").concat(urlParams.getAll("must_contain")).filter(Boolean);
  if (mustIn.length) $("db-must-in").value = mustIn.join(", ");
  const mustOut = urlParams.getAll("must_not").concat(urlParams.getAll("must_not_contain")).filter(Boolean);
  if (mustOut.length) $("db-must-out").value = mustOut.join(", ");
  if (urlParams.get("include_unowned") === "true" || urlParams.get("unowned") === "1") {
    $("db-unowned").checked = true;
  }
  $("db-apply").addEventListener("click", loadBrowser);
  $("db-reset").addEventListener("click", () => {
    $("db-q").value = "";
    $("db-origin").value = "source";
    $("db-cohort").value = "all";
    $("db-label").value = "";
    $("db-must-in").value = "";
    $("db-must-out").value = "";
    $("db-unowned").checked = false;
    loadBrowser();
  });
  $("db-unowned").addEventListener("change", loadBrowser);
  $("db-origin").addEventListener("change", loadBrowser);
  $("db-cohort").addEventListener("change", loadBrowser);
  for (const id of ["db-q", "db-label", "db-must-in", "db-must-out"]) {
    $(id).addEventListener("keydown", (event) => {
      if (event.key === "Enter") loadBrowser();
    });
  }
  $("modal").addEventListener("click", (event) => { if (event.target === $("modal")) closeModal(); });
  document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeModal(); });
  await loadBrowser();
}

start();
