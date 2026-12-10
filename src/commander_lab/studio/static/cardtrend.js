"use strict";

const cardtrendGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
const cardTrendPct = (...args) => {
  const render = () => StudioUI.pct(...args);
  return StudioUI.withWorkspacePresentation ? StudioUI.withWorkspacePresentation(render) : render();
};
const cardTrendNum = (...args) => {
  const render = () => StudioUI.num(...args);
  return StudioUI.withWorkspacePresentation ? StudioUI.withWorkspacePresentation(render) : render();
};
// Per-card corpus trend from stored deck dates (#1550): recent vs. older deduplicated decks.
// Separate from EDHREC, playgroup, tournament and strength-index figures (weight 0).
// DOM only through h() and text nodes; numbers only through StudioUI.num / StudioUI.pct.

const CARD_TREND_WINDOWS = [
  { days: 90, label: (cardtrendGerman ? "90 Tage" : "90 days") },
  { days: 180, label: (cardtrendGerman ? "180 Tage (Standard)" : "180 days (default)") },
  { days: 365, label: (cardtrendGerman ? "365 Tage" : "365 days") },
];

const CARD_TREND_SOURCES = [
  { value: "edhrec", label: (cardtrendGerman ? "EDHREC (Standard)" : "EDHREC (default)") },
  { value: "archidekt", label: "Archidekt" },
];

const CARD_TREND_BRACKETS = [
  { value: "", label: (cardtrendGerman ? "Alle Brackets der Quelle (Standard)" : "All source brackets (default)") },
  { value: "bracket:1", label: (cardtrendGerman ? "Bracket 1 (kleine Kohorte)" : "Bracket 1 (small cohort)") },
  { value: "bracket:2", label: (cardtrendGerman ? "Bracket 2 (kleine Kohorte)" : "Bracket 2 (small cohort)") },
  { value: "bracket:3", label: (cardtrendGerman ? "Bracket 3 (kleine Kohorte)" : "Bracket 3 (small cohort)") },
  { value: "bracket:4", label: (cardtrendGerman ? "Bracket 4 (kleine Kohorte)" : "Bracket 4 (small cohort)") },
  { value: "bracket:5", label: (cardtrendGerman ? "Bracket 5 (kleine Kohorte)" : "Bracket 5 (small cohort)") },
];

function cardTrendSourceLabel(source) {
  const found = CARD_TREND_SOURCES.find((opt) => opt.value === (source || "edhrec"));
  return found ? found.label.replace((cardtrendGerman ? " (Standard)" : " (default)"), "") : String(source);
}

function cardTrendBracketLabel(bracket) {
  const found = CARD_TREND_BRACKETS.find((opt) => opt.value === (bracket || ""));
  return found ? found.label.replace((cardtrendGerman ? " (Standard)" : " (default)"), "").replace((cardtrendGerman ? " (kleine Kohorte)" : " (small cohort)"), "") : String(bracket);
}

// Column head: the chosen source and bracket are part of the label, so no number is read
// against another cohort.
function cardTrendHeaderLabel(trendState, source, bracket) {
  const src = trendState && trendState.source ? trendState.source : source;
  const brk = trendState ? (trendState.bracket || "") : bracket;
  return (cardtrendGerman ? `Trend (jung vs. alt) · ${cardTrendSourceLabel(src)} · ${cardTrendBracketLabel(brk)}` : `Trend (recent vs. older) · ${cardTrendSourceLabel(src)} · ${cardTrendBracketLabel(brk)}`);
}

function cardTrendPp(diff) {
  if (diff === null || diff === undefined) return (cardtrendGerman ? "unbekannt" : "unknown");
  const pp = diff * 100;
  return `${pp > 0 ? "+" : ""}${cardTrendNum(pp, 1)} pp`;
}

function cardTrendInterval(low, high) {
  if (low === null || low === undefined || high === null || high === undefined) return (cardtrendGerman ? "unbekannt" : "unknown");
  const a = low * 100;
  const b = high * 100;
  const left = `${a > 0 ? "+" : ""}${cardTrendNum(a, 1)}`;
  const right = `${b > 0 ? "+" : ""}${cardTrendNum(b, 1)}`;
  return `[${left}; ${right}] pp`;
}

function cardTrendRatio(hits, total) {
  if (total === null || total === undefined || total <= 0) return (cardtrendGerman ? "unbekannt" : "unknown");
  return `${cardTrendNum(hits, 0)} / ${cardTrendNum(total, 0)}`;
}

function cardTrendSortValue(trendState, cardId) {
  if (!trendState || !trendState.map) return null;
  const item = trendState.map.get(cardId);
  if (!item || item.status !== "ok" || item.diff === null || item.diff === undefined) return null;
  return item.diff;
}

function cardTrendCell(h, trendState, cardId) {
  if (!trendState || !trendState.map) {
    return h("td", { class: "num muted", title: (cardtrendGerman ? "Trend aus dem Deck-Datum des eigenen Korpus lädt …" : "Loading trends by deck date from the local corpus …") }, "–");
  }
  const item = trendState.map.get(cardId);
  if (!item || item.status === "unknown") {
    return h("td", { class: "num muted", title: (cardtrendGerman ? "Mindestens ein Zeitfenster enthält 0 Decks (unbekannt)." : "At least one window has no decks (unknown).") }, (cardtrendGerman ? "unbekannt" : "unknown"));
  }
  if (item.status === "too_few_data") {
    const tip = (cardtrendGerman ? `Zu wenig Daten (jung: ${cardTrendRatio(item.recent_hits, item.recent_total)}, alt: ${cardTrendRatio(item.older_hits, item.older_total)}; Mindestzahl je Fenster: ${cardTrendNum(trendState.min_decks_per_window, 0)}).` : `Too little data (recent: ${cardTrendRatio(item.recent_hits, item.recent_total)}, older: ${cardTrendRatio(item.older_hits, item.older_total)}; minimum per window: ${cardTrendNum(trendState.min_decks_per_window, 0)}).`);
    return h("td", { class: "num muted", title: tip }, (cardtrendGerman ? "zu wenig Daten" : "too little data"));
  }
  const bracketWarning = cardTrendBracketWarning(trendState);
  const context = (cardtrendGerman ? `Quelle ${cardTrendSourceLabel(trendState.source)}, ${cardTrendBracketLabel(trendState.bracket)}` : `Source: ${cardTrendSourceLabel(trendState.source)}, ${cardTrendBracketLabel(trendState.bracket)}`);
  const counts = (cardtrendGerman ? `Jung: ${cardTrendRatio(item.recent_hits, item.recent_total)} (${cardTrendPct(item.recent_share, 1)}) · ` : `Recent: ${cardTrendRatio(item.recent_hits, item.recent_total)} (${cardTrendPct(item.recent_share, 1)}) · `)
    + (cardtrendGerman ? `Alt: ${cardTrendRatio(item.older_hits, item.older_total)} (${cardTrendPct(item.older_share, 1)})` : `Older: ${cardTrendRatio(item.older_hits, item.older_total)} (${cardTrendPct(item.older_share, 1)})`);
  if (item.status === "new_in_recent_window") {
    const tip = (cardtrendGerman ? `${counts} · im alten Fenster nicht erschienen / neue Karte: ein Erscheinungstermin, kein Trend, kein Pfeil · ${context}` : `${counts} · no appearances in the older window: a single observation period, not a trend · ${context}`)
      + (bracketWarning ? ` · ${bracketWarning}` : "");
    return h("td", { class: "num muted", title: tip }, (cardtrendGerman ? "neu (im alten Fenster nicht erschienen)" : "new (no appearances in the older window)"));
  }
  const dirLabel = item.direction === "rising"
    ? (cardtrendGerman ? `steigend (Intervall > 0 und mindestens ${cardTrendMinPp(trendState)} pp)` : `rising (interval > 0 and at least ${cardTrendMinPp(trendState)} pp)`)
    : item.direction === "falling"
      ? (cardtrendGerman ? `fallend (Intervall < 0 und mindestens ${cardTrendMinPp(trendState)} pp)` : `falling (interval < 0 and at least ${cardTrendMinPp(trendState)} pp)`)
      : item.excludes_zero
        ? (cardtrendGerman ? `kein Pfeil: Unterschied unter ${cardTrendMinPp(trendState)} pp` : `no arrow: difference below ${cardTrendMinPp(trendState)} pp`)
        : (cardtrendGerman ? "kein Pfeil: Intervall enthält 0" : "no arrow: interval includes zero");
  const tip = `${counts} · `
    + (cardtrendGerman ? `95 %-Intervall (Newcombe): ${cardTrendInterval(item.ci_low, item.ci_high)} · ${dirLabel} · ` : `95% interval (Newcombe): ${cardTrendInterval(item.ci_low, item.ci_high)} · ${dirLabel} · `)
    + (cardtrendGerman ? `${context} · Datenstand ${trendState.data_as_of || "unbekannt"} · ` : `${context} · data as of ${trendState.data_as_of || "unknown"} · `)
    + (cardtrendGerman ? "Viele Karten werden ohne Mehrfachtest-Korrektur geprüft: ein Pfeil kann Zufall sein · Verbreitung ist nicht Stärke" : "Many cards are tested without correction for multiple comparisons, so an arrow may be due to chance. Usage is not strength.")
    + (bracketWarning ? ` · ${bracketWarning}` : "");
  const arrow = item.direction === "rising" ? "▲ " : item.direction === "falling" ? "▼ " : "";
  const cls = item.direction === "rising" || item.direction === "falling" ? "num" : "num muted";
  return h("td", { class: cls, title: tip }, `${arrow}${cardTrendPp(item.diff)} ${cardTrendInterval(item.ci_low, item.ci_high)}`);
}

function cardTrendMinPp(trendState) {
  const value = trendState && typeof trendState.min_arrow_diff === "number" ? trendState.min_arrow_diff * 100 : 2;
  return cardTrendNum(value, 0);
}

function cardTrendBracketWarning(data) {
  return data.bracket
    ? (cardtrendGerman ? `Bracket-Filter aktiv (${cardTrendBracketLabel(data.bracket)}). Jüngere Gruppen in einem Bracket sind klein; der Trend ist daher unsicherer als für alle Quelldecks.` : `Bracket filter active (${cardTrendBracketLabel(data.bracket)}). Recent cohorts within a bracket are small, so this trend is less certain than for the entire source corpus.`)
    : "";
}

function cardTrendWarnings(data) {
  const out = [];
  if (data.bracket) out.push(cardTrendBracketWarning(data));
  if (data.status === "unknown" || data.status === "too_few_data") {
    const recent = cardTrendNum(data.recent_total, 0), older = cardTrendNum(data.older_total, 0);
    out.push(data.status === "unknown"
      ? (cardtrendGerman ? `Mindestens ein Zeitfenster enthält keine Decks (jung: ${recent}, alt: ${older}); Trend unbekannt.` : `At least one window has no decks (recent: ${recent}, older: ${older}); trend unknown.`)
      : (cardtrendGerman ? `Zu wenig Daten für einen Trend (Mindestzahl je Fenster: ${cardTrendNum(data.min_decks_per_window, 0)}, jung: ${recent}, alt: ${older}).` : `Too little data for a trend (minimum per window: ${cardTrendNum(data.min_decks_per_window, 0)}, recent: ${recent}, older: ${older}).`));
  }
  if (data.excluded_no_date > 0) out.push(`${cardTrendNum(data.excluded_no_date, 0)} deduplicated decks have no valid deck date and are excluded from both windows.`);
  return out;
}

async function renderCardTrendBox(slot, card, deps) {
  const { h, loadTrend } = deps;
  slot.replaceChildren(
    h("h3", {}, (cardtrendGerman ? "Trend im eigenen Korpus (jung vs. alt)" : "Trend in the local corpus (recent vs. older)")),
    h("p", { class: "muted" }, (cardtrendGerman ? "Lädt Trenddaten aus dem Deck-Datum des eigenen Korpus …" : "Loading trends by deck date from the local corpus …")),
  );

  let data;
  try {
    data = await loadTrend();
  } catch (error) {
    slot.replaceChildren(
      h("h3", {}, (cardtrendGerman ? "Trend im eigenen Korpus (jung vs. alt)" : "Trend in the local corpus (recent vs. older)")),
      h("p", { class: "muted" }, (cardtrendGerman ? "Trenddaten nicht lesbar: " : "Could not load trend data: ") + StudioUI.englishError(error)),
    );
    return;
  }

  const item = data && data.map ? data.map.get(card.card_id) : null;
  const windowSelect = h(
    "select",
    {
      "aria-label": (cardtrendGerman ? "Fenstergrenze für den Trend" : "Trend window"),
      onchange: (event) => {
        const days = Number(event.target.value);
        deps.onSettingsChange(days, data.bracket || "", data.source || "edhrec");
        renderCardTrendBox(slot, card, deps);
      },
    },
    CARD_TREND_WINDOWS.map((opt) =>
      h("option", { value: String(opt.days), selected: opt.days === data.recent_days }, opt.label)),
  );
  const bracketSelect = h(
    "select",
    {
      "aria-label": (cardtrendGerman ? "Bracket-Filter für den Trend" : "Trend bracket filter"),
      onchange: (event) => {
        deps.onSettingsChange(data.recent_days, event.target.value, data.source || "edhrec");
        renderCardTrendBox(slot, card, deps);
      },
    },
    CARD_TREND_BRACKETS.map((opt) =>
      h("option", { value: opt.value, selected: opt.value === (data.bracket || "") }, opt.label)),
  );

  const sourceSelect = h(
    "select",
    {
      "aria-label": (cardtrendGerman ? "Quelle für den Trend (nie gemischt)" : "Trend source (never combined)"),
      onchange: (event) => {
        deps.onSettingsChange(data.recent_days, data.bracket || "", event.target.value);
        renderCardTrendBox(slot, card, deps);
      },
    },
    CARD_TREND_SOURCES.map((opt) =>
      h("option", { value: opt.value, selected: opt.value === (data.source || "edhrec") }, opt.label)),
  );

  const controls = h(
    "div",
    { class: "actions" },
    h("label", {}, (cardtrendGerman ? "Jung-Fenster " : "Recent window "), windowSelect),
    h("label", {}, (cardtrendGerman ? "Quelle " : "Source "), sourceSelect),
    h("label", {}, "Bracket ", bracketSelect),
  );

  let diffText;
  let intervalText;
  let statusNote;
  if (!item || item.status === "unknown") {
    diffText = (cardtrendGerman ? "unbekannt" : "unknown");
    intervalText = (cardtrendGerman ? "unbekannt" : "unknown");
    statusNote = (cardtrendGerman ? "Mindestens ein Zeitfenster enthält 0 Decks (unbekannt)." : "At least one window has no decks (unknown).");
  } else if (item.status === "too_few_data") {
    diffText = (cardtrendGerman ? "zu wenig Daten" : "too little data");
    intervalText = (cardtrendGerman ? "zu wenig Daten" : "too little data");
    statusNote = (cardtrendGerman ? `Unter der Mindestzahl von ${cardTrendNum(data.min_decks_per_window, 0)} Decks je Fenster.` : `Fewer than the minimum of ${cardTrendNum(data.min_decks_per_window, 0)} decks per window.`);
  } else if (item.status === "new_in_recent_window") {
    diffText = (cardtrendGerman ? "neu (im alten Fenster nicht erschienen)" : "new (no appearances in the older window)");
    intervalText = (cardtrendGerman ? "kein Pfeil" : "no arrow");
    statusNote = (cardtrendGerman ? "Im alten Fenster nicht erschienen / neue Karte: ein Erscheinungstermin, kein Trend." : "No appearances in the older window: a single observation period, not a trend.");
  } else {
    diffText = cardTrendPp(item.diff);
    intervalText = cardTrendInterval(item.ci_low, item.ci_high);
    const minPp = cardTrendMinPp(data);
    statusNote = item.direction === "rising"
      ? (cardtrendGerman ? `▲ steigend: 95 %-Intervall (Newcombe) liegt vollständig über 0 und der Unterschied beträgt mindestens ${minPp} Prozentpunkte.` : `▲ Rising: the 95% Newcombe interval is entirely above zero and the difference is at least ${minPp} percentage points.`)
      : item.direction === "falling"
        ? (cardtrendGerman ? `▼ fallend: 95 %-Intervall (Newcombe) liegt vollständig unter 0 und der Unterschied beträgt mindestens ${minPp} Prozentpunkte.` : `▼ Falling: the 95% Newcombe interval is entirely below zero and the difference is at least ${minPp} percentage points.`)
        : item.excludes_zero
          ? (cardtrendGerman ? `Kein Pfeil: Das Intervall schließt 0 aus, der Unterschied liegt aber unter ${minPp} Prozentpunkten.` : `No arrow: the interval excludes zero, but the difference is below ${minPp} percentage points.`)
          : (cardtrendGerman ? "Kein Pfeil: 95 %-Intervall (Newcombe) schließt 0 ein (kein eindeutiger Unterschied)." : "No arrow: the 95% Newcombe interval includes zero (no clear difference).");
  }

  const recentHits = item ? item.recent_hits : 0;
  const recentTotal = item ? item.recent_total : data.recent_total;
  const recentShare = item ? item.recent_share : null;
  const olderHits = item ? item.older_hits : 0;
  const olderTotal = item ? item.older_total : data.older_total;
  const olderShare = item ? item.older_share : null;

  const table = h(
    "div",
    { class: "table-wrap" },
    h(
      "table",
      {},
      h(
        "thead",
        {},
        h(
          "tr",
          {},
          h("th", {}, (cardtrendGerman ? "Zeitfenster" : "Window")),
          h("th", { class: "num" }, (cardtrendGerman ? "mit Karte / Decks" : "Decks with card / total")),
          h("th", { class: "num" }, (cardtrendGerman ? "Anteil" : "Share")),
        ),
      ),
      h(
        "tbody",
        {},
        h(
          "tr",
          { class: recentTotal > 0 && recentTotal < data.min_decks_per_window ? "low" : "" },
          h("td", {}, data.cutoff_date ? (cardtrendGerman ? `Jung (ab ${data.cutoff_date})` : `Recent (since ${data.cutoff_date})`) : (cardtrendGerman ? "Jung" : "Recent")),
          h("td", { class: "num" }, cardTrendRatio(recentHits, recentTotal)),
          h("td", { class: "num" }, recentShare === null ? (cardtrendGerman ? "unbekannt" : "unknown") : cardTrendPct(recentShare, 1)),
        ),
        h(
          "tr",
          { class: olderTotal > 0 && olderTotal < data.min_decks_per_window ? "low" : "" },
          h("td", {}, data.cutoff_date ? (cardtrendGerman ? `Alt (vor ${data.cutoff_date})` : `Older (before ${data.cutoff_date})`) : (cardtrendGerman ? "Alt" : "Older")),
          h("td", { class: "num" }, cardTrendRatio(olderHits, olderTotal)),
          h("td", { class: "num" }, olderShare === null ? (cardtrendGerman ? "unbekannt" : "unknown") : cardTrendPct(olderShare, 1)),
        ),
        h(
          "tr",
          {},
          h("td", {}, (cardtrendGerman ? "Differenz (jung − alt) · 95 %-Intervall" : "Difference (recent − older) · 95% interval")),
          h("td", { class: "num" }, diffText),
          h("td", { class: "num" }, intervalText),
        ),
      ),
    ),
  );

  const provenance = h(
    "p",
    { class: "note" },
    `Derived from deduplicated source decks in the local corpus (corpus_deck.deck_date), with no new network fetch. Source: ${cardTrendSourceLabel(data.source)} (never combined with the other source), ${cardTrendBracketLabel(data.bracket)}. Data as of: ${data.data_as_of || (cardtrendGerman ? "unbekannt" : "unknown")}`
    + (data.cutoff_date ? (cardtrendGerman ? ` · Fenstergrenze: ${data.cutoff_date} (${cardTrendNum(data.recent_days, 0)} Tage)` : ` · cutoff date: ${data.cutoff_date} (${cardTrendNum(data.recent_days, 0)} days)`) : "")
    + (cardtrendGerman ? ` · Mindestzahl je Fenster: ${cardTrendNum(data.min_decks_per_window, 0)}. ${statusNote}` : ` · minimum decks per window: ${cardTrendNum(data.min_decks_per_window, 0)}. ${statusNote}`),
  );

  const warnings = cardTrendWarnings(data);
  const warningList = warnings.length ? h("ul", { class: "note" }, warnings.map((text) => h("li", {}, text))) : null;
  const limits = h("ul", { class: "note" }, [
    (cardtrendGerman ? "Das Datum bezieht sich auf das Speichern oder die letzte Bearbeitung an der Quelle, nicht auf das Erstellen." : "The date is when the list was saved or last edited at the source, not when it was created."),
    (cardtrendGerman ? "Quellen (EDHREC und Archidekt) werden nie zusammengelegt. Der Trend gilt nur für die gewählte Quelle." : "Sources (EDHREC and Archidekt) are never combined. The trend applies only to the selected source."),
    (cardtrendGerman ? "Jüngere Gruppen in einem Bracket sind klein. Standard sind alle Brackets einer Quelle; ein einzelnes Bracket zeigt eine Warnung." : "Recent cohorts within a bracket are small. The default is all brackets from one source; selecting one bracket shows a warning."),
    (cardtrendGerman ? `Alle Karten werden ohne Korrektur für Mehrfachvergleiche geprüft; einzelne Pfeile können Zufall sein. Für einen Pfeil ist außerdem ein Unterschied von mindestens ${cardTrendMinPp(data)} Prozentpunkten nötig. Eine im älteren Fenster nicht vertretene Karte ist neu, kein Trend.` : `All cards are tested without correction for multiple comparisons, so individual arrows can be due to chance. An arrow also needs a difference of at least ${cardTrendMinPp(data)} percentage points. A card absent from the older window is new, not a trend.`),
    (cardtrendGerman ? "Verbreitung ist nicht Stärke. Trends zählen nicht zum Stärkeindex und bleiben von EDHREC-, Playgroup- und Turnierwerten getrennt." : "Usage is not strength. Trends do not contribute to the strength index and remain separate from EDHREC, Playgroup, and tournament figures."),
  ].map((text) => h("li", {}, text)));

  slot.replaceChildren(
    ...([
      h("h3", {}, (cardtrendGerman ? "Trend im eigenen Korpus (jung vs. alt)" : "Trend in the local corpus (recent vs. older)")),
      controls,
      table,
      provenance,
      warningList,
      limits,
    ].filter(Boolean)),
  );
}
