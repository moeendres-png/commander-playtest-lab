"use strict";

const $ = (id) => document.getElementById(id);
const h = StudioUI.h;
const api = StudioUI.api;
// replaceChildren passes null straight to the DOM (it would show the text "null"): StudioUI.kids drops empty children.
const kids = StudioUI.kids;
const copy = (en, de) => typeof StudioLocale !== "undefined" && StudioLocale.language === "de" ? de : en;
const PENDING_TOAST_KEY = "studio.pendingToast";
const SECTION_LABELS = {
  commander: "Commander",
  main: copy("Main deck", "Hauptdeck"),
  mainboard: copy("Main deck", "Hauptdeck"),
  sideboard: "Sideboard",
  maybeboard: "Maybeboard",
  companion: "Companion",
};

function deckBrowserError(error) {
  // Keep the API's existing German messages unchanged for other callers.
  if (error?.status === 409) return copy("The deck was copied at the same time elsewhere. Try again.", "Das Deck wurde gleichzeitig an anderer Stelle kopiert. Versuche es erneut.");
  if (error?.status === 503) return copy("The Studio store is busy. Try again.", "Der Studio-Speicher ist beschäftigt. Versuche es erneut.");
  if (error?.detail === "Keine bekannten Karten im Quelldeck gefunden.") {
    return copy("No recognized cards were found in the source deck.", "Keine bekannten Karten im Quelldeck gefunden.");
  }
  return copy(StudioUI.englishError, StudioUI.germanError)(error);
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
    copy(`Created “${copied.name}” (${StudioUI.num(copied.copied_total_cards, 0)}/${StudioUI.num(copied.source_total_cards, 0)} cards copied).`, `Kopie „${copied.name}“ angelegt (${StudioUI.num(copied.copied_total_cards, 0)}/${StudioUI.num(copied.source_total_cards, 0)} Karten).`),
  ];
  if (copied.unowned_cards > 0) {
    parts.push(copy(`${StudioUI.num(copied.unowned_cards, 0)} not in your collection (still marked as missing).`, `${StudioUI.num(copied.unowned_cards, 0)} nicht in deiner Sammlung (bleiben als fehlend markiert).`));
  }
  if (unresolvedCount > 0) {
    parts.push(copy(`${StudioUI.num(unresolvedCount, 0)} cards could not be matched in the catalog.`, `${StudioUI.num(unresolvedCount, 0)} Karten im Katalog nicht auflösbar.`));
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

// Card names contain commas ("Teferi, Time Raveler"): only a semicolon or a line separates them.
const joinCardList = (names) => names.join("; ");
function parseCardList(raw) {
  return (raw || "")
    .split(/[;\n]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function closeModal() {
  $("modal").hidden = true;
}

let browserTicket = 0, detailTicket = 0; // only the newest request may draw
async function openDeckDetail(item) {
  const mine = ++detailTicket;
  const box = $("modal-box");
  box.className = "plain";
  box.replaceChildren(h("h2", {}, item.name), StudioUI.loading(copy("Loading deck list …", "Deckliste lädt …")));
  $("modal").hidden = false;
  try {
    const detail = await api(`/api/deck-browser/${encodeURIComponent(item.id)}`);
    if (mine !== detailTicket) return;
    const cards = detail.cards || [];
    const inColl = cards.filter((c) => c.in_collection).reduce((acc, c) => acc + (c.quantity || 1), 0);
    const total = cards.reduce((acc, c) => acc + (c.quantity || 1), 0);
    const tbl = h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {},
        h("th", {}, copy("Section", "Sektion")),
        h("th", { class: "num" }, copy("Quantity", "Anzahl")),
        h("th", {}, copy("Card", "Karte")),
        h("th", {}, copy("Collection", "Sammlung")))),
      h("tbody", {}, cards.map((c) => h("tr", {},
        h("td", {}, Object.hasOwn(SECTION_LABELS, c.section) ? SECTION_LABELS[c.section] : c.section),
        h("td", { class: "num" }, StudioUI.num(c.quantity, 0)),
        h("td", {}, c.name),
        h("td", {}, c.in_collection ? copy(`${StudioUI.num(c.available, 0)} available / ${StudioUI.num(c.owned, 0)} owned`, `${StudioUI.num(c.available, 0)} frei / ${StudioUI.num(c.owned, 0)} im Besitz`) : h("span", { class: "muted" }, copy("not in your collection", "nicht in deiner Sammlung"))))))));

    let copiedDeck = null;
    const statusNote = h("p", { class: "note", id: "deck-detail-action-status", hidden: true });
    const copyBtn = h("button", {
      type: "button",
      id: "deck-detail-copy-builder",
      class: "primary",
    }, copy("Open a copy in the deck builder", "Als Kopie im Deckbau öffnen"));
    const playBtn = h("button", {
      type: "button",
      id: "deck-detail-start-game",
    }, copy("Start a game with this deck", "Partie mit diesem Deck starten"));
    const closeBtn = h("button", { type: "button", onclick: closeModal }, copy("Close", "Schließen"));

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
        if (copied.commanders && copied.commanders.length) {
          const msg = buildCopyToast(
            copied,
            copy("Opened in the deck builder: review the deck list, check missing cards, or start a game.", "Im Deckbau geöffnet: Kartenliste prüfen, fehlende Karten sichten oder eine Partie starten.")
          );
          rememberPendingToast(msg);
          StudioUI.toast(msg);
          location.href = `index.html?commander=${encodeURIComponent(copied.commanders[0])}&deck=${encodeURIComponent(copied.deck_id)}&branch=${encodeURIComponent(copied.branch || "main")}`;
          return;
        }
        const msg = buildCopyToast(
          copied,
          copy("No commander was recognized for this copy, so it cannot be opened directly in the deck builder.", "Für diese Kopie wurde kein Commander erkannt; sie kann nicht direkt im Deckbau geöffnet werden.")
        );
        statusNote.textContent = msg;
        statusNote.hidden = false;
        StudioUI.toast(msg);
      } catch (error) {
        StudioUI.toast(copy("Could not create a copy: ", "Kopie konnte nicht angelegt werden: ") + deckBrowserError(error), "error");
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
          msg = copy(`Selected “${detail.name}” for seat 1. Check the opponents and seed before starting the game.`, `„${detail.name}“ für Sitz 1 vorausgewählt. Prüfe Gegner und Seed und starte die Partie.`);
        } else {
          const copied = await ensureCopy();
          revisionId = copied.revision_id;
          msg = buildCopyToast(
            copied,
            copy("Selected for seat 1. Check the opponents and seed before starting the game.", "Für die neue Partie auf Sitz 1 vorausgewählt. Prüfe Gegner und Seed und starte die Partie.")
          );
        }
        rememberPendingToast(msg);
        StudioUI.toast(msg);
        location.href = `spielen.html?revision=${encodeURIComponent(revisionId)}`;
      } catch (error) {
        StudioUI.toast(copy("Could not set up the game: ", "Partie konnte nicht vorbereitet werden: ") + deckBrowserError(error), "error");
      } finally {
        setBusy(false);
      }
    });

    box.replaceChildren(...kids(
      h("h2", {}, detail.name),
      h("p", { class: "note" },
        copy(
          `Read-only view (${detail.origin === "saved" ? "Saved Studio deck" : `Source deck · ${detail.platform || "Corpus"}`})`,
          `Nur-Lese-Ansicht (${detail.origin === "saved" ? "Gespeichertes Studio-Deck" : `Quelldeck · ${detail.platform || "Korpus"}`})`
        ) +
        copy(` · ${StudioUI.num(inColl, 0)} of ${StudioUI.num(total, 0)} cards in your collection.`, ` · ${StudioUI.num(inColl, 0)} von ${StudioUI.num(total, 0)} Karten in deiner Sammlung.`)),
      detail.url ? h("p", {}, h("a", { href: detail.url, target: "_blank", rel: "noopener" }, copy("Open source link ↗", "Quelladresse öffnen ↗"))) : null,
      statusNote,
      tbl,
      h("div", { class: "actions" }, copyBtn, playBtn, closeBtn)
    ));
  } catch (error) {
    if (mine !== detailTicket) return;
    box.replaceChildren(
      h("h2", {}, item.name),
      h("p", { class: "muted" }, copy("Could not load the deck list: ", "Deckliste nicht lesbar: ") + deckBrowserError(error)),
      h("div", { class: "actions" }, h("button", { type: "button", onclick: closeModal }, copy("Close", "Schließen")))
    );
  }
}

function formatCohortLabel(key, count) {
  const names = {
    all: copy("All", "alle"),
    tuned: "Brackets 4 + 5 (Tuned)",
    turnier_cedh: copy("Tournament / cEDH", "Turnier / cEDH"),
    community: "Community",
    "bracket:1": "Bracket 1",
    "bracket:2": "Bracket 2",
    "bracket:3": "Bracket 3",
    "bracket:4": "Bracket 4",
    "bracket:5": "Bracket 5 (cEDH)",
    "tam:active_91": copy("Tam active reference (91)", "Tam Aktiv-Referenz (91)"),
    "tam:curated_b2_4": copy("Tam curated Brackets 2–4", "Tam kuratiert Bracket 2–4"),
    "tam:curated_unbracketed": copy("Tam curated unbracketed", "Tam kuratiert ohne Bracket"),
  };
  let label = Object.hasOwn(names, key) ? names[key] : null;
  if (!label) {
    const colon = String(key).indexOf(":");
    if (colon > 0) {
      const prefix = String(key).slice(0, colon);
      const rest = String(key).slice(colon + 1);
      const prefixes = {
        bracket: "Bracket",
        source: copy("Source", "Quelle"),
        variant: copy("Variant", "Variante"),
        tam: "Tam",
      };
      label = Object.hasOwn(prefixes, prefix) ? `${prefixes[prefix]}: ${rest}` : String(key);
    } else {
      label = String(key);
    }
  }
  return typeof count === "number" && count > 0 ? `${label} (${StudioUI.num(count, 0)})` : label;
}

async function loadCohorts() {
  if (!state.commander) return;
  try {
    const list = await api(`/api/cohorts?commander=${encodeURIComponent(state.commander)}`);
    if (!Array.isArray(list) || !list.length) return;
    const select = $("db-cohort");
    const previous = select.value || "all";
    const opts = [];
    const seen = new Set();
    for (const item of list) {
      const key = typeof item === "string" ? item : item && item.cohort;
      if (!key || seen.has(key)) continue;
      seen.add(key);
      const count = item && typeof item.decks === "number" ? item.decks : null;
      opts.push(h("option", { value: key }, formatCohortLabel(key, count)));
    }
    if (!opts.length) return;
    select.replaceChildren(...opts);
    select.value = seen.has(previous) ? previous : opts[0].value;
  } catch (error) {
    /* keep static fallback cohort options if /api/cohorts fails */
  }
}

function renderBrowser() {
  const data = state.data;
  if (!data) return;
  const total = data.total_decks || 0;
  const small = Boolean(data.small_sample);
  const counts = data.origin_counts || {};
  const originBreakdown = counts.source && counts.saved
    ? copy(`${StudioUI.num(counts.source, 0)} source deck${counts.source === 1 ? "" : "s"} + ${StudioUI.num(counts.saved, 0)} saved Studio deck${counts.saved === 1 ? "" : "s"}`, `${StudioUI.num(counts.source, 0)} Quelldeck${counts.source === 1 ? "" : "s"} + ${StudioUI.num(counts.saved, 0)} gespeicherte${counts.saved === 1 ? "s" : ""} Studio-Deck${counts.saved === 1 ? "" : "s"}`)
    : "";
  const activeFilters = [];
  if (state.commander) activeFilters.push(`Commander: ${state.commander}`);
  if (state.origin !== "all") activeFilters.push(copy(`Origin: ${state.origin === "saved" ? "Studio" : "Source decks"}`, `Herkunft: ${state.origin === "saved" ? "Studio" : "Quelldecks"}`));
  if (state.cohort !== "all") {
    const cohort = $("db-cohort").selectedOptions?.[0];
    activeFilters.push(copy(`Cohort: ${cohort ? cohort.textContent : formatCohortLabel(state.cohort)}`, `Gruppe: ${cohort ? cohort.textContent : formatCohortLabel(state.cohort)}`));
  }
  if (state.label) activeFilters.push(copy(`Label/tag: ${state.label}`, `Label/Tag: ${state.label}`));
  if (state.mustIn.length) activeFilters.push(copy(`Contains: ${joinCardList(state.mustIn)}`, `Enthält: ${joinCardList(state.mustIn)}`));
  if (state.mustOut.length) activeFilters.push(copy(`Excludes: ${joinCardList(state.mustOut)}`, `Ohne: ${joinCardList(state.mustOut)}`));
  const unknown = data.filters?.unknown_cards || [];
  if (unknown.length) activeFilters.push(copy(`Card not recognized: ${joinCardList(unknown)}`, `Karte nicht erkannt: ${joinCardList(unknown)}`));

  $("db-summary").replaceChildren(...kids(
    h("b", {}, copy(`${StudioUI.num(total, 0)} decks match these filters`, `${StudioUI.num(total, 0)} Decks passen zu diesen Filtern`)),
    originBreakdown ? ` (= ${originBreakdown})` : null,
    activeFilters.length ? ` · Filter: ${activeFilters.join(" · ")}` : copy(" · all matching decks", " · alle passenden Decks"),
    " ",
    small ? h("span", { class: "pill low" }, copy(`Small sample (< ${StudioUI.num(data.small_denominator || 30, 0)} decks)`, `Kleine Stichprobe (< ${StudioUI.num(data.small_denominator || 30, 0)} Decks)`)) : null
  ));

  const decksBox = $("db-decks");
  const decks = data.decks || [];
  if (!decks.length) {
    decksBox.replaceChildren(h("p", { class: "muted" }, copy("No decks match these filters.", "Keine Decks passen zu den gewählten Filtern.")));
  } else {
    const tbl = h("div", { class: "table-wrap" }, h("table", { id: "deck-browser-table" },
      h("thead", {}, h("tr", {},
        h("th", {}, copy("Deck / ID", "Deck / Kennung")),
        h("th", {}, "Commander"),
        h("th", {}, copy("Origin / platform", "Herkunft / Plattform")),
        h("th", {}, copy("Cohort / bracket", "Gruppe / Bracket")),
        h("th", {}, copy("Labels / tags", "Marken / Tags")),
        h("th", { class: "num" }, copy("Cards", "Karten")),
        h("th", {}, copy("Date", "Datum")),
        h("th", {}, ""))),
      h("tbody", {}, decks.map((d) => h("tr", {},
        h("td", { class: "name", onclick: () => openDeckDetail(d) }, d.name),
        h("td", {}, d.commander || "–"),
        h("td", {}, d.origin === "saved" ? copy("Saved (Studio)", "Gespeichert (Studio)") : (d.platform || copy("Source deck", "Quelldeck"))),
        h("td", {}, d.bracket || (d.cohort ? formatCohortLabel(d.cohort) : "–")),
        h("td", {}, (d.labels || []).length ? d.labels.slice(0, 4).join(", ") : "–"),
        h("td", { class: "num" }, d.cards === null || d.cards === undefined ? "–" : StudioUI.num(d.cards, 0)),
        h("td", {}, d.deck_date || "–"),
        h("td", {}, h("button", { type: "button", class: "small", onclick: () => openDeckDetail(d) }, copy("View", "Ansehen"))))))));
    decksBox.replaceChildren(
      h("h3", {}, copy(`Filtered decks (showing ${StudioUI.num(decks.length, 0)} of ${StudioUI.num(total, 0)})`, `Gefilterte Decks (${StudioUI.num(decks.length, 0)} von ${StudioUI.num(total, 0)} angezeigt)`)),
      tbl
    );
  }

  const coBox = $("db-cooccurrence");
  const coRows = data.cooccurrence || [];
  if (!total) {
    coBox.replaceChildren(
      h("h3", {}, copy("Card co-occurrence in matching decks", "Karten-Kookkurrenz in der Filtermenge")),
      h("p", { class: "muted" }, copy("No matching decks (denominator: 0).", "Keine Decks in der Filtermenge (Nenner: 0)."))
    );
    return;
  }
  const coTable = coRows.length
    ? h("div", { class: "table-wrap" }, h("table", { id: "deck-browser-cooccurrence" },
        h("thead", {}, h("tr", {},
          h("th", {}, copy("Card (excluding basic lands)", "Karte (ohne Standardländer)")),
          h("th", { class: "num" }, "Decks (n/N)"),
          h("th", { class: "num" }, copy("Share", "Anteil")),
          h("th", {}, copy("Collection", "Sammlung")),
          h("th", {}, ""))),
        h("tbody", {}, coRows.map((row) => h("tr", { class: small ? "low" : "" },
          h("td", {}, row.name),
          h("td", { class: "num" }, `${StudioUI.num(row.decks, 0)}/${StudioUI.num(row.of, 0)}`),
          h("td", { class: "num" }, `${StudioUI.num(100 * row.share, 1)} %`),
          h("td", {}, row.in_collection ? copy(`${StudioUI.num(row.available, 0)} available / ${StudioUI.num(row.owned, 0)}`, `${StudioUI.num(row.available, 0)} frei / ${StudioUI.num(row.owned, 0)} im Besitz`) : h("span", { class: "muted" }, copy("not in your collection", "nicht in deiner Sammlung"))),
          h("td", {},
            h("button", {
              type: "button",
              class: "small",
              title: copy("Filter to decks containing this card", "Nur Decks mit dieser Karte anzeigen"),
              onclick: () => {
                if (!state.mustIn.includes(row.name)) {
                  state.mustIn.push(row.name);
                  $("db-must-in").value = joinCardList(state.mustIn);
                  loadBrowser();
                }
              },
            }, "+ Filter")))))))
    : h("p", { class: "muted" }, copy("No additional cards in these matching decks.", "Keine weiteren Karten in dieser Filtermenge gefunden."));

  coBox.replaceChildren(...kids(
    h("h3", {}, copy(`Card co-occurrence (denominator: ${StudioUI.num(total, 0)} decks)`, `Karten-Kookkurrenz (Nenner: ${StudioUI.num(total, 0)} Decks)`)),
    originBreakdown ? h("p", { class: "note" }, copy(`${StudioUI.num(total, 0)} decks = ${originBreakdown}. Both groups are included here. Select “Source decks only” to isolate the corpus.`, `${StudioUI.num(total, 0)} Decks = ${originBreakdown}. Beide Gruppen sind enthalten. „Nur Quelldecks“ beschränkt die Ansicht auf den Korpus.`)) : null,
    small ? h("p", { class: "pill low" }, copy(`Small sample: only ${StudioUI.num(total, 0)} matching decks (< ${StudioUI.num(data.small_denominator || 30, 0)}).`, `Kleine Stichprobe: nur ${StudioUI.num(total, 0)} passende Decks (< ${StudioUI.num(data.small_denominator || 30, 0)}).`)) : null,
    h("p", { class: "note" }, copy("Counts only for the current filters: how many matching decks contain each card (n of N and percentage). Select “+ Filter” to keep only decks containing that card.", "Reine Zählung für die aktuelle Filtermenge: Wie viele passende Decks enthalten die jeweilige Karte (n von N und Prozent)? Mit „+ Filter“ bleiben nur Decks mit dieser Karte.")),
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

  $("db-decks").replaceChildren(StudioUI.loading(copy("Filtering decks …", "Decks werden gefiltert …")));
  const mine = ++browserTicket;
  try {
    const data = await api("/api/deck-browser?" + params.toString());
    if (mine !== browserTicket) return;
    state.data = data;
    renderBrowser();
  } catch (error) {
    if (mine !== browserTicket) return;
    $("db-decks").replaceChildren(h("p", { class: "muted" }, copy("Could not load the Deck Browser: ", "Deck-Browser konnte nicht geladen werden: ") + deckBrowserError(error)));
  }
}

async function start() {
  await StudioCommander.fill($("commander-select"));
  state.commander = StudioCommander.current || "";
  StudioUI.dataState($("data-state"), state.commander);
  await loadCohorts();
  const urlParams = new URLSearchParams(location.search);
  if (urlParams.get("q")) $("db-q").value = urlParams.get("q");
  if (urlParams.get("origin")) $("db-origin").value = urlParams.get("origin");
  if (urlParams.get("cohort")) $("db-cohort").value = urlParams.get("cohort");
  if (urlParams.get("label")) $("db-label").value = urlParams.get("label");
  const mustIn = urlParams.getAll("must").concat(urlParams.getAll("must_contain")).filter(Boolean);
  if (mustIn.length) $("db-must-in").value = joinCardList(mustIn);
  const mustOut = urlParams.getAll("must_not").concat(urlParams.getAll("must_not_contain")).filter(Boolean);
  if (mustOut.length) $("db-must-out").value = joinCardList(mustOut);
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
