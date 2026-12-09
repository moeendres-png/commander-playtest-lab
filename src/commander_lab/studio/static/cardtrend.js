"use strict";
// Per-card corpus trend from stored deck dates (#1550): recent vs. older deduplicated decks.
// Separate from EDHREC, playgroup, tournament and strength-index figures (weight 0).
// DOM only through h() and text nodes; numbers only through StudioUI.num / StudioUI.pct.

const CARD_TREND_WINDOWS = [
  { days: 90, label: "90 days" },
  { days: 180, label: "180 days (default)" },
  { days: 365, label: "365 days" },
];

const CARD_TREND_SOURCES = [
  { value: "edhrec", label: "EDHREC (default)" },
  { value: "archidekt", label: "Archidekt" },
];

const CARD_TREND_BRACKETS = [
  { value: "", label: "All source brackets (default)" },
  { value: "bracket:1", label: "Bracket 1 (small cohort)" },
  { value: "bracket:2", label: "Bracket 2 (small cohort)" },
  { value: "bracket:3", label: "Bracket 3 (small cohort)" },
  { value: "bracket:4", label: "Bracket 4 (small cohort)" },
  { value: "bracket:5", label: "Bracket 5 (small cohort)" },
];

function cardTrendSourceLabel(source) {
  const found = CARD_TREND_SOURCES.find((opt) => opt.value === (source || "edhrec"));
  return found ? found.label.replace(" (default)", "") : String(source);
}

function cardTrendBracketLabel(bracket) {
  const found = CARD_TREND_BRACKETS.find((opt) => opt.value === (bracket || ""));
  return found ? found.label.replace(" (default)", "").replace(" (small cohort)", "") : String(bracket);
}

// Column head: the chosen source and bracket are part of the label, so no number is read
// against another cohort.
function cardTrendHeaderLabel(trendState, source, bracket) {
  const src = trendState && trendState.source ? trendState.source : source;
  const brk = trendState ? (trendState.bracket || "") : bracket;
  return `Trend (recent vs. older) · ${cardTrendSourceLabel(src)} · ${cardTrendBracketLabel(brk)}`;
}

function cardTrendPp(diff) {
  if (diff === null || diff === undefined) return "unknown";
  const pp = diff * 100;
  return `${pp > 0 ? "+" : ""}${StudioUI.num(pp, 1)} pp`;
}

function cardTrendInterval(low, high) {
  if (low === null || low === undefined || high === null || high === undefined) return "unknown";
  const a = low * 100;
  const b = high * 100;
  const left = `${a > 0 ? "+" : ""}${StudioUI.num(a, 1)}`;
  const right = `${b > 0 ? "+" : ""}${StudioUI.num(b, 1)}`;
  return `[${left}; ${right}] pp`;
}

function cardTrendRatio(hits, total) {
  if (total === null || total === undefined || total <= 0) return "unknown";
  return `${StudioUI.num(hits, 0)} / ${StudioUI.num(total, 0)}`;
}

function cardTrendSortValue(trendState, cardId) {
  if (!trendState || !trendState.map) return null;
  const item = trendState.map.get(cardId);
  if (!item || item.status !== "ok" || item.diff === null || item.diff === undefined) return null;
  return item.diff;
}

function cardTrendCell(h, trendState, cardId) {
  if (!trendState || !trendState.map) {
    return h("td", { class: "num muted", title: "Loading trends by deck date from the local corpus …" }, "–");
  }
  const item = trendState.map.get(cardId);
  if (!item || item.status === "unknown") {
    return h("td", { class: "num muted", title: "At least one window has no decks (unknown)." }, "unknown");
  }
  if (item.status === "too_few_data") {
    const tip = `Too little data (recent: ${cardTrendRatio(item.recent_hits, item.recent_total)}, older: ${cardTrendRatio(item.older_hits, item.older_total)}; minimum per window: ${StudioUI.num(trendState.min_decks_per_window, 0)}).`;
    return h("td", { class: "num muted", title: tip }, "too little data");
  }
  const bracketWarning = cardTrendBracketWarning(trendState);
  const context = `Source: ${cardTrendSourceLabel(trendState.source)}, ${cardTrendBracketLabel(trendState.bracket)}`;
  const counts = `Recent: ${cardTrendRatio(item.recent_hits, item.recent_total)} (${StudioUI.pct(item.recent_share, 1)}) · `
    + `Older: ${cardTrendRatio(item.older_hits, item.older_total)} (${StudioUI.pct(item.older_share, 1)})`;
  if (item.status === "new_in_recent_window") {
    const tip = `${counts} · no appearances in the older window: a single observation period, not a trend · ${context}`
      + (bracketWarning ? ` · ${bracketWarning}` : "");
    return h("td", { class: "num muted", title: tip }, "new (no appearances in the older window)");
  }
  const dirLabel = item.direction === "rising"
    ? `rising (interval > 0 and at least ${cardTrendMinPp(trendState)} pp)`
    : item.direction === "falling"
      ? `falling (interval < 0 and at least ${cardTrendMinPp(trendState)} pp)`
      : item.excludes_zero
        ? `no arrow: difference below ${cardTrendMinPp(trendState)} pp`
        : "no arrow: interval includes zero";
  const tip = `${counts} · `
    + `95% interval (Newcombe): ${cardTrendInterval(item.ci_low, item.ci_high)} · ${dirLabel} · `
    + `${context} · data as of ${trendState.data_as_of || "unknown"} · `
    + "Many cards are tested without correction for multiple comparisons, so an arrow may be due to chance. Usage is not strength."
    + (bracketWarning ? ` · ${bracketWarning}` : "");
  const arrow = item.direction === "rising" ? "▲ " : item.direction === "falling" ? "▼ " : "";
  const cls = item.direction === "rising" || item.direction === "falling" ? "num" : "num muted";
  return h("td", { class: cls, title: tip }, `${arrow}${cardTrendPp(item.diff)} ${cardTrendInterval(item.ci_low, item.ci_high)}`);
}

function cardTrendMinPp(trendState) {
  const value = trendState && typeof trendState.min_arrow_diff === "number" ? trendState.min_arrow_diff * 100 : 2;
  return StudioUI.num(value, 0);
}

function cardTrendBracketWarning(data) {
  return data.bracket
    ? `Bracket filter active (${cardTrendBracketLabel(data.bracket)}). Recent cohorts within a bracket are small, so this trend is less certain than for the entire source corpus.`
    : "";
}

function cardTrendWarnings(data) {
  const out = [];
  if (data.bracket) out.push(cardTrendBracketWarning(data));
  if (data.status === "unknown" || data.status === "too_few_data") {
    const recent = StudioUI.num(data.recent_total, 0), older = StudioUI.num(data.older_total, 0);
    out.push(data.status === "unknown"
      ? `At least one window has no decks (recent: ${recent}, older: ${older}); trend unknown.`
      : `Too little data for a trend (minimum per window: ${StudioUI.num(data.min_decks_per_window, 0)}, recent: ${recent}, older: ${older}).`);
  }
  if (data.excluded_no_date > 0) out.push(`${StudioUI.num(data.excluded_no_date, 0)} deduplicated decks have no valid deck date and are excluded from both windows.`);
  return out;
}

async function renderCardTrendBox(slot, card, deps) {
  const { h, loadTrend } = deps;
  slot.replaceChildren(
    h("h3", {}, "Trend in the local corpus (recent vs. older)"),
    h("p", { class: "muted" }, "Loading trends by deck date from the local corpus …"),
  );

  let data;
  try {
    data = await loadTrend();
  } catch (error) {
    slot.replaceChildren(
      h("h3", {}, "Trend in the local corpus (recent vs. older)"),
      h("p", { class: "muted" }, "Could not load trend data: " + StudioUI.englishError(error)),
    );
    return;
  }

  const item = data && data.map ? data.map.get(card.card_id) : null;
  const windowSelect = h(
    "select",
    {
      "aria-label": "Trend window",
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
      "aria-label": "Trend bracket filter",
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
      "aria-label": "Trend source (never combined)",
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
    h("label", {}, "Recent window ", windowSelect),
    h("label", {}, "Source ", sourceSelect),
    h("label", {}, "Bracket ", bracketSelect),
  );

  let diffText;
  let intervalText;
  let statusNote;
  if (!item || item.status === "unknown") {
    diffText = "unknown";
    intervalText = "unknown";
    statusNote = "At least one window has no decks (unknown).";
  } else if (item.status === "too_few_data") {
    diffText = "too little data";
    intervalText = "too little data";
    statusNote = `Fewer than the minimum of ${StudioUI.num(data.min_decks_per_window, 0)} decks per window.`;
  } else if (item.status === "new_in_recent_window") {
    diffText = "new (no appearances in the older window)";
    intervalText = "no arrow";
    statusNote = "No appearances in the older window: a single observation period, not a trend.";
  } else {
    diffText = cardTrendPp(item.diff);
    intervalText = cardTrendInterval(item.ci_low, item.ci_high);
    const minPp = cardTrendMinPp(data);
    statusNote = item.direction === "rising"
      ? `▲ Rising: the 95% Newcombe interval is entirely above zero and the difference is at least ${minPp} percentage points.`
      : item.direction === "falling"
        ? `▼ Falling: the 95% Newcombe interval is entirely below zero and the difference is at least ${minPp} percentage points.`
        : item.excludes_zero
          ? `No arrow: the interval excludes zero, but the difference is below ${minPp} percentage points.`
          : "No arrow: the 95% Newcombe interval includes zero (no clear difference).";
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
          h("th", {}, "Window"),
          h("th", { class: "num" }, "Decks with card / total"),
          h("th", { class: "num" }, "Share"),
        ),
      ),
      h(
        "tbody",
        {},
        h(
          "tr",
          { class: recentTotal > 0 && recentTotal < data.min_decks_per_window ? "low" : "" },
          h("td", {}, data.cutoff_date ? `Recent (since ${data.cutoff_date})` : "Recent"),
          h("td", { class: "num" }, cardTrendRatio(recentHits, recentTotal)),
          h("td", { class: "num" }, recentShare === null ? "unknown" : StudioUI.pct(recentShare, 1)),
        ),
        h(
          "tr",
          { class: olderTotal > 0 && olderTotal < data.min_decks_per_window ? "low" : "" },
          h("td", {}, data.cutoff_date ? `Older (before ${data.cutoff_date})` : "Older"),
          h("td", { class: "num" }, cardTrendRatio(olderHits, olderTotal)),
          h("td", { class: "num" }, olderShare === null ? "unknown" : StudioUI.pct(olderShare, 1)),
        ),
        h(
          "tr",
          {},
          h("td", {}, "Difference (recent − older) · 95% interval"),
          h("td", { class: "num" }, diffText),
          h("td", { class: "num" }, intervalText),
        ),
      ),
    ),
  );

  const provenance = h(
    "p",
    { class: "note" },
    `Derived from deduplicated source decks in the local corpus (corpus_deck.deck_date), with no new network fetch. Source: ${cardTrendSourceLabel(data.source)} (never combined with the other source), ${cardTrendBracketLabel(data.bracket)}. Data as of: ${data.data_as_of || "unknown"}`
    + (data.cutoff_date ? ` · cutoff date: ${data.cutoff_date} (${StudioUI.num(data.recent_days, 0)} days)` : "")
    + ` · minimum decks per window: ${StudioUI.num(data.min_decks_per_window, 0)}. ${statusNote}`,
  );

  const warnings = cardTrendWarnings(data);
  const warningList = warnings.length ? h("ul", { class: "note" }, warnings.map((text) => h("li", {}, text))) : null;
  const limits = h("ul", { class: "note" }, [
    "The date is when the list was saved or last edited at the source, not when it was created.",
    "Sources (EDHREC and Archidekt) are never combined. The trend applies only to the selected source.",
    "Recent cohorts within a bracket are small. The default is all brackets from one source; selecting one bracket shows a warning.",
    `All cards are tested without correction for multiple comparisons, so individual arrows can be due to chance. An arrow also needs a difference of at least ${cardTrendMinPp(data)} percentage points. A card absent from the older window is new, not a trend.`,
    "Usage is not strength. Trends do not contribute to the strength index and remain separate from EDHREC, Playgroup, and tournament figures.",
  ].map((text) => h("li", {}, text)));

  slot.replaceChildren(
    ...([
      h("h3", {}, "Trend in the local corpus (recent vs. older)"),
      controls,
      table,
      provenance,
      warningList,
      limits,
    ].filter(Boolean)),
  );
}
