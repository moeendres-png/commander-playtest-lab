"use strict";
// Commander Studio: dedicated Data Health & Sources page (#daten).
// Strictly counts-only (n / N, UNKNOWN never 0, no private card-name or deck-URL leakage).

const $ = (id) => document.getElementById(id);
const UNKNOWN = "unknown";
const isUnknown = (value) => value === null || value === undefined || value === "" || value === "unbekannt" || value === "UNKNOWN";
const knownText = (value) => (isUnknown(value) ? UNKNOWN : value);
const unknown = (text = UNKNOWN) => h("span", { class: "unknown" }, text);

const NOT_MEASURED_LABELS = {
  pilot_knowledge_for_collection: "Pilot knowledge of collection cards",
  engine_card_support_for_collection: "Engine support for collection cards",
  collection_changes_since_last_export: "Collection changes since the last export",
};
const SOURCE_BRACKET_ORIGIN = {
  archidekt: "Archidekt (reported by the deck owner)",
  edhrec: "EDHREC (platform classification or self-reported)",
  moxfield: "Moxfield (reported by the deck owner)",
  topdeck: "TopDeck (tournament classification)",
};
const GC_BAND_LABELS = {
  "gc_band:0": "0 Game Changers",
  "gc_band:1-3": "1–3 Game Changers",
  "gc_band:4+": "4+ Game Changers",
  "gc_band:unknown": "Unknown (missing or unknown markings, or unresolved cards)",
};
const LAYER_STATUS_LABELS = {
  COMPLETE: "Complete",
  PARTIAL: "Partial",
  MISSING: "Missing",
  PRESENT: "Present",
  NOT_PROVIDED: "Not provided",
};

function bracketOrigin(platform) {
  if (!platform) return UNKNOWN;
  const key = String(platform).trim().toLowerCase();
  return Object.hasOwn(SOURCE_BRACKET_ORIGIN, key)
    ? SOURCE_BRACKET_ORIGIN[key]
    : `${platform} (declared by the platform)`;
}

function gcBandProvenance(meta) {
  const basis = "Derived from deck lists and the Game Changer list";
  if (meta.marking_status === "missing") return `${basis}: no markings stored, so bands are unknown.`;
  if (meta.list_date) return `${basis} (markings dated ${meta.list_date}).`;
  const imported = meta.list_imported_at ? ` (imported ${meta.list_imported_at})` : "";
  return `${basis}. Marking date unknown${imported}.`;
}

function signalRateAlert(alarm) {
  const labels = {
    null_reason_rate: "Unknown values",
    zero_numerator_rate: "Zero numerators with a positive denominator",
  };
  const kind = Object.hasOwn(labels, alarm.alarm_type) ? labels[alarm.alarm_type] : alarm.alarm_type || UNKNOWN;
  const commander = alarm.commander ? ` [${alarm.commander}]` : "";
  const rate = alarm.rate === null || alarm.rate === undefined ? UNKNOWN : StudioUI.pct(alarm.rate, 1);
  const threshold = alarm.threshold === null || alarm.threshold === undefined ? UNKNOWN : StudioUI.pct(alarm.threshold, 0);
  return `${alarm.signal_name || UNKNOWN}${commander}: ${kind}, ${nf(alarm.count)}/${nf(alarm.denominator)} (${rate}), threshold > ${threshold}.`;
}

function isRenderNode(value) {
  return Boolean(
    value
    && typeof value === "object"
    && (value.nodeType || (typeof value.tag === "string" && Array.isArray(value.children)))
  );
}

function safeCell(value) {
  if (value === null || value === undefined) return "–";
  if (isRenderNode(value)) return value;
  if (Array.isArray(value)) return value.map(safeCell);
  if (typeof value === "object") return UNKNOWN;
  return value;
}

const h = (tag, props, ...children) => StudioUI.h(tag, props, ...children.map(safeCell));
const nf = (value) => (isUnknown(value) || typeof value === "object" ? UNKNOWN : StudioUI.num(value, 0));
const shareText = (obj) => {
  if (!obj || obj.count === null || obj.count === undefined || obj.of === null || obj.of === undefined) {
    return UNKNOWN;
  }
  return obj.of ? `${nf(obj.count)} / ${nf(obj.of)} (${StudioUI.pct(obj.count / obj.of, 1)})` : `${nf(obj.count)} / 0`;
};

function formatFingerprint(fp) {
  if (typeof fp === "string" && fp.trim()) {
    const clean = fp.trim();
    return h("code", { title: clean }, clean.slice(0, 16));
  }
  if (fp && typeof fp === "object") {
    for (const candidate of [fp.digest, fp.card_role, fp.card_role_claim]) {
      if (typeof candidate === "string" && candidate.trim()) {
        const clean = candidate.trim();
        return h("code", { title: clean }, clean.slice(0, 16));
      }
    }
  }
  return "–";
}

function simpleTable(heads, rows) {
  return h("div", { class: "table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, heads.map((label) => h("th", { scope: "col" }, label)))),
    h("tbody", {}, rows.map((row) => h("tr", {}, row.map((cell) => h("td", {}, safeCell(cell))))))
  ));
}

function kvTable(pairs) {
  return simpleTable(["Metric", "Value"], pairs);
}

function renderBridge(report) {
  const host = $("data-bridge");
  const bq = report.bridge_qualification || {};
  const stateCode = bq.status || bq.state || "UNKNOWN";
  const badgeCls = stateCode === "ALIGNED_WITH_SEALED_EPOCH" || stateCode === "SEALED" ? "good" : "warn";
  const notMeasured = Array.isArray(report.not_measured_here) ? report.not_measured_here : [];
  host.replaceChildren(...[
    h("h2", {}, "System & bridge status"),
    h("p", { class: "muted" }, report.privacy || "Counts only: no card names, deck URLs, or notes."),
    kvTable([
      ["Report schema", report.schema || "–"],
      ["Generated on", report.generated_on || "–"],
      ["Bridge qualification", h("span", { class: `badge ${badgeCls}` }, String(stateCode))],
      ["Bridge note", bq.reason || bq.note || "–"],
    ]),
    notMeasured.length
      ? h("p", { class: "rule" }, `Not measured here: ${notMeasured.map((key) => Object.hasOwn(NOT_MEASURED_LABELS, key) ? NOT_MEASURED_LABELS[key] : key).join(" · ")}`)
      : null,
  ].filter(Boolean));
}

function sourceStatusNodes(report) {
  const ss = report.source_status;
  if (!ss) return [];
  const details = Array.isArray(ss.details) ? ss.details : [];
  const decks = ss.deck_file_sources || {};
  const unknownTitles = Array.isArray(ss.date_unknown_titles) ? ss.date_unknown_titles : [];
  const rows = details.map((src) => [
    src.title || "–",
    src.data_class || "–",
    nf(src.rows_in_store),
    isUnknown(src.snapshot_date) ? unknown() : src.snapshot_date,
    isUnknown(src.age_days) ? unknown() : `${nf(src.age_days)} days`,
    src.address_stored ? "yes" : "no",
  ]);
  return [
    h("h3", {}, "Data freshness by source"),
    kvTable([
      ["Sources with a retrieval date (excluding individual deck files)", shareText(ss.date_known)],
      ["Stored values that are not valid dates", nf(ss.date_unknown_of_which_value_not_a_date)],
      ["Sources with a stored address", shareText(ss.address_stored)],
      ["Deck files: retrieval date (counted as one group)", `${knownText(decks.retrieval_date)} (${nf(decks.total)} files)`],
      ["Deck files: author's save date (not a retrieval date)", `${nf(decks.author_save_date_known)} / ${nf(decks.total)}`],
      ["License and access", ss.licence_and_access === "nicht im Store erfasst (keine Spalte); weder frei noch offen belegt"
        ? "Not recorded in the store (no field). Free or open access has not been established."
        : knownText(ss.licence_and_access)],
    ]),
    h("p", { class: "rule" }, `Date provenance: ${String(knownText(ss.snapshot_date_origin)).replace(/\bunbekannt\b/g, UNKNOWN)}. Rows: ${knownText(ss.rows_in_store_origin)}.`),
    unknownTitles.length
      ? h("details", {}, h("summary", {}, `Unknown date (${nf(unknownTitles.length)})`), h("ul", {}, ...unknownTitles.map((title) => h("li", {}, title))))
      : null,
    rows.length
      ? h("details", {}, h("summary", {}, `All sources (${nf(rows.length)})`), simpleTable(["Source", "Data class", "Rows in store", "Retrieval date", "Age", "Address stored"], rows))
      : null,
  ].filter(Boolean);
}

function renderSources(status, report) {
  const host = $("data-sources");
  const inv = status.source_inventory || {};
  const sc = inv.status_counts || {};
  const ic = status.image_cache;
  const layers = Array.isArray(status.source_layers) ? status.source_layers : [];
  const fresh = status.freshness || {};
  const recent = Array.isArray(status.sources) ? status.sources : [];

  const cacheText = !ic
    ? UNKNOWN
    : ic.cache_enabled
      ? `${nf(ic.files)} files (${StudioUI.num(ic.megabytes, 1)} MB)`
      : "disabled";

  const ac = inv.access_status_counts || {};
  const stockOnly = Number(inv.verified_access_prohibited) || 0;
  const verifiedOpen = Number(sc.VERIFIED) - stockOnly;
  const verifiedText = Number.isFinite(verifiedOpen) ? nf(verifiedOpen) : nf(sc.VERIFIED);
  const summary = h("p", { class: "muted" },
    `Registered sources: ${nf(inv.total_sources)} (Verified: ${verifiedText}, Existing data from sources that prohibit retrieval (owner decision #1557: existing data only, no new retrievals): ${nf(stockOnly)}, Under review: ${nf(sc.REVIEW)}, Unavailable: ${nf(sc.UNAVAILABLE)}) · Image cache: ${cacheText}`);
  const accessLine = h("p", { class: "rule" },
    `Automated retrieval per registry: allowed ${nf(ac.ok)}, allowed with conditions ${nf(ac.ok_with_conditions)}, unclear ${nf(ac.unclear)}, prohibited ${nf(ac.prohibited)}.`);

  const layerRows = layers.map((item) => [
    StudioUI.sourceLayerLabel(item.layer) || "–",
    nf(item.sources),
    item.sources ? `${nf(item.dated)}/${nf(item.sources)}` : nf(item.dated),
    item.oldest || unknown("–"),
    item.newest || unknown("–"),
    item.undated_note === "Datum nicht im Store" ? "Date not recorded in the store" : item.undated_note || "–",
  ]);

  const recentRows = recent.slice(0, 12).map((src) => [
    src.title || "–",
    src.data_class || "–",
    isUnknown(src.snapshot_date) ? unknown("–") : src.snapshot_date,
    src.imported_at ? String(src.imported_at).slice(0, 19).replace("T", " ") : "–",
  ]);

  const freshLine = fresh.total_sources !== undefined
    ? h("p", { class: "rule" },
        `Freshness: ${nf(fresh.with_snapshot_date)}/${nf(fresh.total_sources)} sources with a snapshot date (oldest: ${fresh.oldest_snapshot || "–"}, newest: ${fresh.newest_snapshot || "–"}).`)
    : null;

  host.replaceChildren(...[
    h("h2", {}, "Source registry & freshness"),
    summary,
    accessLine,
    layerRows.length
      ? simpleTable(["Layer / source", "Sources", "Dated", "Oldest", "Newest", "Note"], layerRows)
      : h("p", { class: "muted" }, "No layer metadata available."),
    recentRows.length
      ? h("details", {}, h("summary", {}, `Recent imports (${nf(recent.length)})`), simpleTable(["Source", "Data class", "Snapshot", "Imported (UTC)"], recentRows))
      : null,
    freshLine,
    ...sourceStatusNodes(report || {}),
  ].filter(Boolean));
}

function renderCollection(report) {
  const host = $("data-collection");
  const col = report.collection || {};
  const scry = report.scryfall_facts || {};
  const rul = report.rulings || {};
  const fallbacks = report.fallbacks_used || {};
  const fbEntries = Object.entries(fallbacks);

  const staleNode = scry.stale === true
    ? h("span", { class: "badge warn" }, `stale (> ${nf(scry.stale_after_days)} days)`)
    : scry.stale === false
      ? h("span", { class: "badge good" }, "current")
      : unknown();

  host.replaceChildren(
    h("h2", {}, "Collection, Scryfall & import checks"),
    kvTable([
      ["Collection cards (identities)", nf(col.identities)],
      ["Inventory rows", nf(col.inventory_rows)],
      ["Cards with an Oracle ID", shareText(col.with_oracle_id)],
      ["Exact quantity known", shareText(col.quantity_exact)],
      ["Quantity never verified", shareText(col.never_verified)],
      ["Scryfall Oracle IDs in store", nf(scry.oracle_ids)],
      ["Scryfall snapshot date", h("span", {}, knownText(scry.snapshot_date), " ", staleNode)],
      ["Scryfall cards without an image", shareText(scry.without_image)],
      ["Official rulings (rows / cards)", `${nf(rul.rows)} / ${nf(rul.cards_with_rulings)}`],
      ["Collection cards with a ruling", shareText(rul.collection_cards_with_rulings)],
    ]),
    fbEntries.length
      ? h("div", { class: "section" },
          h("h3", {}, "Defensive field fallbacks (#1453)"),
          simpleTable(["Fallback key", "Count"], fbEntries.map(([k, v]) => [k, nf(v)])))
      : h("p", { class: "rule" }, "Defensive field fallbacks (#1453): 0 triggered.")
  );
}

function renderRoles(report, roleAudit) {
  const host = $("data-roles");
  const roles = report.roles || {};
  const origins = roles.by_origin || {};
  const originRows = Object.entries(origins).map(([key, val]) => [
    key,
    nf(val.claims),
    nf(val.cards),
  ]);

  const auditNodes = [];
  if (roleAudit && (roleAudit.pool_total !== undefined || roleAudit.claims_by_origin)) {
    const pairs = [];
    if (roleAudit.pool_total !== undefined) {
      pairs.push(["Pool cards checked", nf(roleAudit.pool_total)]);
      pairs.push(["With at least one role", `${nf(roleAudit.pool_tagged)}/${nf(roleAudit.pool_total)}`]);
      pairs.push(["Without a role", `${nf(roleAudit.pool_untagged)}/${nf(roleAudit.pool_total)}`]);
    }
    const cbo = roleAudit.pool_claims_by_origin || roleAudit.claims_by_origin || {};
    for (const [originKey, count] of Object.entries(cbo)) {
      pairs.push([`Claims (${originKey})`, nf(count)]);
    }
    if (pairs.length) {
      auditNodes.push(
        h("h3", {}, "Role audit (Tagger vs. heuristic)"),
        kvTable(pairs)
      );
    }
  }

  host.replaceChildren(...[
    h("h2", {}, "Role & taxonomy health"),
    kvTable([
      ["Vocabulary size", nf(roles.vocabulary)],
      ["Collection cards with at least one role", shareText(roles.collection_with_any_role)],
      ["Collection cards without a role", shareText(roles.collection_without_any_role)],
      ["Collection cards with a Tagger-based role", shareText(roles.collection_with_tagger_based_role)],
      ["Corpus decks with role counts", shareText(roles.corpus_decks_with_role_counts)],
      ["Role fingerprint", formatFingerprint(roles.fingerprint)],
    ]),
    originRows.length ? simpleTable(["Origin (role_origin)", "Claims", "Cards"], originRows) : null,
    ...auditNodes,
  ].filter(Boolean));
}

function renderCorpus(report) {
  const host = $("data-corpus");
  const corpus = report.corpus || {};
  const obs = report.observations || {};
  const uni = report.universes || {};
  const cmds = report.commanders || {};
  const alarms = Array.isArray(report.signal_rate_alarms) ? report.signal_rate_alarms : [];

  const cohortRows = Object.entries(corpus.by_cohort || {}).map(([k, v]) => [k, nf(v)]);
  const cmdDetails = Array.isArray(cmds.details) ? cmds.details : [];
  const cmdRows = cmdDetails.map((d) => [
    d.commander || "–",
    d.in_collection ? "yes" : "no",
    d.pool ? `${nf(d.pool.legal_cards)} (unknown legality: ${nf(d.pool.excluded_legality_unknown)})` : "–",
    Array.isArray(d.signal_rate_alarms) && d.signal_rate_alarms.length
      ? h("span", { class: "badge warn" }, `${nf(d.signal_rate_alarms.length)} alerts`)
      : h("span", { class: "badge good" }, "0 alerts"),
  ]);

  const gcTab = report.gc_band_crosstab || null;
  const gcNodes = [];
  if (gcTab && gcTab.rows && Array.isArray(gcTab.bracket_columns)) {
    const cols = gcTab.bracket_columns;
    const heads = ["Game Changer band", ...cols.map((c) => (c === "ohne_bracket" ? "No bracket" : c === "multiple" ? "Multiple brackets" : c)), "Total (n/N)", "Decks with unresolved cards (card count)"];
    // "unbekannt": no marking, unknown marking or unresolved cards; never counted as 0.
    const bandKeys = Object.keys(GC_BAND_LABELS);
    const gcRows = bandKeys
      .filter((k) => gcTab.rows[k])
      .map((k) => {
        const row = gcTab.rows[k];
        return [
          GC_BAND_LABELS[k],
          ...cols.map((c) => nf((row.by_bracket || {})[c] ?? 0)),
          `${nf(row.total)} / ${nf(row.of)}`,
          `${nf(row.decks_with_unresolved ?? 0)} (${nf(row.unresolved_cards ?? 0)})`,
        ];
      });
    const origins = Object.values(gcTab.declared_bracket_origins || {});
    const originRows = origins.map((item) => [
      item.platform || "–",
      bracketOrigin(item.platform),
      `${nf(item.decks_with_bracket)} / ${nf(item.decks_total)}`,
      `${nf(item.decks_without_bracket)} / ${nf(item.decks_total)}`,
    ]);
    gcNodes.push(
      h("h3", {}, "Game Changer band (rule-derived, not a bracket) vs. declared bracket"),
      h("p", { class: "muted" }, `${gcBandProvenance(gcTab)} A band is not a bracket: the official bracket rules include other criteria that are not checked here.`),
      gcTab.marking_status === "missing"
        ? h("p", { class: "badge warn" }, "No Game Changer markings are stored. Every deck is unknown, not zero Game Changers.")
        : gcTab.marking_status === "partial"
          ? h("p", { class: "muted" }, `Markings are incomplete: ${nf(gcTab.game_changer_cards_unknown)} cards are unmarked. Decks with those cards have an unknown band.`)
          : null,
      gcRows.length ? simpleTable(heads, gcRows) : null,
      originRows.length
        ? simpleTable(["Platform", "Source of declared brackets", "With bracket", "No bracket"], originRows)
        : null
    );
  }

  host.replaceChildren(...[
    h("h2", {}, "Corpus, universes & signal alerts"),
    alarms.length
      ? h("div", { class: "section" },
          h("h3", {}, `Active signal rate alerts (${nf(alarms.length)})`),
          h("ul", {}, ...alarms.map((a) => h("li", { class: "bad" }, signalRateAlert(a)))))
      : h("p", { class: "rule" }, "No active signal rate alerts (> 50% zero or missing)."),
    kvTable([
      ["Total corpus decks", nf(corpus.decks)],
      ["Decks without card rows", shareText(corpus.decks_without_card_rows)],
      ["Main deck size is not 99 cards", shareText(corpus.mainboard_not_99_cards)],
      ["Unknown date", shareText(corpus.date_unknown)],
      ["Card rows without an Oracle ID", shareText(corpus.card_rows_without_oracle_id)],
      ["Observation rows (observation)", nf(obs.rows)],
      ["Observations without a timestamp", shareText(obs.time_unknown)],
      ["Observations without a denominator", shareText(obs.denominator_missing)],
      ["Saved universe profiles", `${nf(uni.profiles)} (below minimum: ${nf(uni.below_min_universe)}/${nf(uni.entries)})`],
      ["Collection cards with unknown legality", nf(cmds.legality_unknown_in_collection)],
    ]),
    cohortRows.length ? simpleTable(["Corpus cohort", "Decks"], cohortRows) : null,
    ...gcNodes,
    cmdRows.length ? simpleTable(["Commander", "In collection", "Legal pool", "Alerts"], cmdRows) : null,
  ].filter(Boolean));
}

function renderLayersAndRecipes(commander, layersPayload) {
  const host = $("data-layers");
  const layerList = layersPayload && Array.isArray(layersPayload.layers) ? layersPayload.layers : [];
  const layerRows = layerList.map((item) => [
    StudioUI.dataLayerLabel(item) || "–",
    nf(item.rows),
    item.pool !== null && item.pool !== undefined ? `${nf(item.covered)}/${nf(item.pool)}` : "–",
    Object.hasOwn(LAYER_STATUS_LABELS, item.status) ? LAYER_STATUS_LABELS[item.status] : item.status || "–",
    StudioUI.importCommandLabel(item.command) || "–",
  ]);

  const recipes = [
    ["Data report (CLI)", "commander-lab studio data-report"],
    ["Refresh Scryfall bulk data", "commander-lab studio import-scryfall --file <oracle-cards.jsonl>"],
    ["Check role audit", "commander-lab studio roles-audit"],
  ];

  host.replaceChildren(...[
    h("h2", {}, `Data layers for ${StudioCommander.shortName(commander)} & offline commands`),
    layerRows.length
      ? simpleTable(["Layer", "Rows", "Pool covered", "Status", "Import command"], layerRows)
      : h("p", { class: "muted" }, "No layer overview is available for this commander."),
    h("h3", {}, "Offline update commands (run on the owner's PC)"),
    simpleTable(["Task", "CLI command"], recipes.map(([label, cmd]) => [label, h("code", {}, cmd)])),
  ].filter(Boolean));
}

let loadTicket = 0;
async function loadAll() {
  const mine = ++loadTicket;
  const commander = $("commander-select").value || StudioCommander.current;
  const ctrls = [$("commander-select"), $("data-refresh")];
  StudioUI.setControlsBusy(ctrls, true);
  $("data-summary").replaceChildren(
    h("span", { class: "busy-inline" }, h("span", { class: "spinner", "aria-hidden": "true" }), ` Refreshing data health (${StudioCommander.shortName(commander)}) …`)
  );
  const sectionSpecs = [
    ["data-bridge", "Checking bridge qualification …"],
    ["data-sources", "Loading source layers & import status …"],
    ["data-collection", "Counting collection inventory …"],
    ["data-roles", "Loading role coverage & audit …"],
    ["data-corpus", "Loading corpus, universes & signal alerts …"],
    ["data-layers", "Loading data layers & offline commands …"],
  ];
  const sectionBusies = new Map();
  for (const [id, title] of sectionSpecs) {
    const host = $(id);
    if (!host) continue;
    const b = StudioUI.createBusyView({ title, lines: 2, compact: true });
    sectionBusies.set(id, b);
    host.replaceChildren(b.el);
  }
  const stopSection = (id) => {
    const b = sectionBusies.get(id);
    if (b) { b.stop(); sectionBusies.delete(id); }
  };
  const showSectionError = (id, err) => {
    stopSection(id);
    const host = $(id);
    if (!host) return;
    // The shared error face (P1 taxonomy) instead of a bare sentence: plain-language
    // sentence, a retry that reloads the page data, diagnostics in the details.
    if (typeof StudioUI !== "undefined" && StudioUI.renderErrorCard && StudioUI.classifyError) {
      const diagnostic = StudioUI.classifyError(err, { context: "data" });
      host.replaceChildren(StudioUI.renderErrorCard({
        ...diagnostic,
        title: "Could not load this section",
        sentence: "The Studio could not load the data for this section.",
        consequence: null,
      }, { retry: () => { void loadAll(); } }));
    } else {
      host.replaceChildren(h("p", { class: "warn" }, "Could not load this section."));
    }
  };
  try {
    const statusP = StudioUI.request("/api/status");
    const reportP = StudioUI.request("/api/data-report");
    const layersP = StudioUI.request(`/api/layers?commander=${encodeURIComponent(commander)}`).catch(() => null);
    const auditP = StudioUI.request(`/api/roles/audit?commander=${encodeURIComponent(commander)}`).catch(() => null);

    layersP.then((layersPayload) => {
      if (mine !== loadTicket) return;
      stopSection("data-layers");
      renderLayersAndRecipes(commander, layersPayload);
    }).catch(() => {});

    reportP.then((report) => {
      if (mine !== loadTicket) return;
      stopSection("data-bridge"); renderBridge(report);
      stopSection("data-collection"); renderCollection(report);
      stopSection("data-corpus"); renderCorpus(report);
      statusP.then((status) => {
        if (mine !== loadTicket) return;
        stopSection("data-sources"); renderSources(status, report);
      }).catch(() => {});
      auditP.then((roleAudit) => {
        if (mine !== loadTicket) return;
        stopSection("data-roles"); renderRoles(report, roleAudit);
      }).catch(() => {});
    }).catch(() => {});

    const [status, report, layersPayload, roleAudit] = await Promise.all([statusP, reportP, layersP, auditP]);
    if (mine !== loadTicket) return;
    for (const id of [...sectionBusies.keys()]) stopSection(id);
    renderBridge(report);
    renderSources(status, report);
    renderCollection(report);
    renderRoles(report, roleAudit);
    renderCorpus(report);
    renderLayersAndRecipes(commander, layersPayload);
    const alarmCount = Array.isArray(report.signal_rate_alarms) ? report.signal_rate_alarms.length : 0;
    const deckCount = (report.corpus || {}).decks;
    $("data-summary").textContent = `As of ${report.generated_on || "–"} · Collection: ${nf((report.collection || {}).identities)} cards · Corpus: ${nf(deckCount)} ${deckCount === 1 ? "deck" : "decks"} · Alerts: ${nf(alarmCount)}`;
  } catch (err) {
    if (mine !== loadTicket) return;
    for (const id of [...sectionBusies.keys()]) showSectionError(id, err);
    $("data-summary").textContent = "Could not load data health.";
    StudioUI.fail("Could not load data health.");
  } finally {
    for (const id of [...sectionBusies.keys()]) stopSection(id);
    StudioUI.setControlsBusy(ctrls, false);
  }
}

async function init() {
  await StudioCommander.fill($("commander-select"));
  $("commander-select").addEventListener("change", () => loadAll());
  $("data-refresh").addEventListener("click", () => { StudioUI.clearSharedCache(); loadAll(); });
  await loadAll();
}

init().catch(() => StudioUI.fail("Could not load data health."));
