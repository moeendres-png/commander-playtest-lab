"use strict";
// Commander Studio: dedicated Data Health & Sources page (#daten).
// Strictly counts-only (n / N, UNKNOWN never 0, no private card-name or deck-URL leakage).

const $ = (id) => document.getElementById(id);
const UNKNOWN = copy("unknown", "unbekannt");
const isUnknown = (value) => value === null || value === undefined || value === "" || value === "unbekannt" || value === "UNKNOWN";
const knownText = (value) => (isUnknown(value) ? UNKNOWN : value);
const unknown = (text = UNKNOWN) => h("span", { class: "unknown" }, text);

const NOT_MEASURED_LABELS = {
  pilot_knowledge_for_collection: copy("Pilot knowledge of collection cards", "Pilotenwissen zu Karten der Sammlung"),
  engine_card_support_for_collection: copy("Engine support for collection cards", "Engine-Unterstützung für Karten der Sammlung"),
  collection_changes_since_last_export: copy("Collection changes since the last export", "Änderungen an der Sammlung seit dem letzten Export"),
};
const SOURCE_BRACKET_ORIGIN = {
  archidekt: copy("Archidekt (reported by the deck owner)", "Archidekt (Angabe des Deck-Autors)"),
  edhrec: copy("EDHREC (platform classification or self-reported)", "EDHREC (Plattform-Einstufung oder Selbstangabe)"),
  moxfield: copy("Moxfield (reported by the deck owner)", "Moxfield (Angabe des Deck-Autors)"),
  topdeck: copy("TopDeck (tournament classification)", "TopDeck (Turnier-Einstufung)"),
};
const GC_BAND_LABELS = {
  "gc_band:0": "0 Game Changers",
  "gc_band:1-3": "1–3 Game Changers",
  "gc_band:4+": "4+ Game Changers",
  "gc_band:unknown": copy("Unknown (missing or unknown markings, or unresolved cards)", "Unbekannt (fehlende oder unbekannte Markierungen oder nicht zugeordnete Karten)"),
};
const LAYER_STATUS_LABELS = {
  COMPLETE: copy("Complete", "Vollständig"),
  PARTIAL: copy("Partial", "Teilweise"),
  MISSING: copy("Missing", "Fehlt"),
  PRESENT: copy("Present", "Vorhanden"),
  NOT_PROVIDED: copy("Not provided", "Nicht angegeben"),
};

function bracketOrigin(platform) {
  if (!platform) return UNKNOWN;
  const key = String(platform).trim().toLowerCase();
  return Object.hasOwn(SOURCE_BRACKET_ORIGIN, key)
    ? SOURCE_BRACKET_ORIGIN[key]
    : copy(`${platform} (declared by the platform)`, `${platform} (Angabe der Plattform)`);
}

function gcBandProvenance(meta) {
  const basis = copy("Derived from deck lists and the Game Changer list", "Aus Decklisten und Game-Changer-Liste abgeleitet");
  if (meta.marking_status === "missing") return copy(`${basis}: no markings stored, so bands are unknown.`, `${basis}: Keine Markierungen gespeichert, Bänder bleiben unbekannt.`);
  if (meta.list_date) return copy(`${basis} (markings dated ${meta.list_date}).`, `${basis} (Markierungen vom ${meta.list_date}).`);
  const imported = meta.list_imported_at ? copy(` (imported ${meta.list_imported_at})`, ` (importiert ${meta.list_imported_at})`) : "";
  return copy(`${basis}. Marking date unknown${imported}.`, `${basis}. Datum der Markierungen unbekannt${imported}.`);
}

function signalRateAlert(alarm) {
  const labels = {
    null_reason_rate: copy("Unknown values", "Unbekannte Werte"),
    zero_numerator_rate: copy("Zero numerators with a positive denominator", "Null-Zähler bei positivem Nenner"),
  };
  const kind = Object.hasOwn(labels, alarm.alarm_type) ? labels[alarm.alarm_type] : alarm.alarm_type || UNKNOWN;
  const commander = alarm.commander ? ` [${alarm.commander}]` : "";
  const rate = alarm.rate === null || alarm.rate === undefined ? UNKNOWN : StudioUI.pct(alarm.rate, 1);
  const threshold = alarm.threshold === null || alarm.threshold === undefined ? UNKNOWN : StudioUI.pct(alarm.threshold, 0);
  return copy(`${alarm.signal_name || UNKNOWN}${commander}: ${kind}, ${nf(alarm.count)}/${nf(alarm.denominator)} (${rate}), threshold > ${threshold}.`, `${alarm.signal_name || UNKNOWN}${commander}: ${kind}, ${nf(alarm.count)}/${nf(alarm.denominator)} (${rate}), Schwelle > ${threshold}.`);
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
  return simpleTable([copy("Metric", "Kennzahl"), copy("Value", "Wert")], pairs);
}

function renderBridge(report) {
  const host = $("data-bridge");
  const bq = report.bridge_qualification || {};
  const stateCode = bq.status || bq.state || "UNKNOWN";
  const badgeCls = stateCode === "ALIGNED_WITH_SEALED_EPOCH" || stateCode === "SEALED" ? "good" : "warn";
  const notMeasured = Array.isArray(report.not_measured_here) ? report.not_measured_here : [];
  host.replaceChildren(...[
    h("h2", {}, copy("System & bridge status", "System- & Bridge-Status")),
    h("p", { class: "muted" }, copy(
      report.privacy || "Counts only: no card names, deck URLs, or notes.",
      "Nur Zählungen: keine Kartennamen (außer den zugehörigen Commander-Namen), keine Deck-Adressen und keine Notizen."
    )),
    kvTable([
      [copy("Report schema", "Berichts-Schema"), report.schema || "–"],
      [copy("Generated on", "Erstellt am"), report.generated_on || "–"],
      [copy("Bridge qualification", "Bridge-Qualifikation"), h("span", { class: `badge ${badgeCls}` }, String(stateCode))],
      [copy("Bridge note", "Bridge-Hinweis"), bq.reason || bq.note || "–"],
    ]),
    notMeasured.length
      ? h("p", { class: "rule" }, copy("Not measured here: ", "Hier bewusst nicht gemessen: ") +
          notMeasured.map((key) => Object.hasOwn(NOT_MEASURED_LABELS, key) ? NOT_MEASURED_LABELS[key] : key).join(" · "))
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
    isUnknown(src.age_days) ? unknown() : copy(`${nf(src.age_days)} days`, `${nf(src.age_days)} Tage`),
    src.address_stored ? copy("yes", "ja") : copy("no", "nein"),
  ]);
  return [
    h("h3", {}, copy("Data freshness by source", "Datenstand je Quelle")),
    kvTable([
      [copy("Sources with a retrieval date (excluding individual deck files)", "Quellen mit Abrufdatum (ohne einzelne Deck-Dateien)"), shareText(ss.date_known)],
      [copy("Stored values that are not valid dates", "Gespeicherte Werte ohne gültiges Datum"), nf(ss.date_unknown_of_which_value_not_a_date)],
      [copy("Sources with a stored address", "Quellen mit gespeicherter Adresse"), shareText(ss.address_stored)],
      [copy("Deck files: retrieval date (counted as one group)", "Deck-Dateien: Abrufdatum (als eine Gruppe gezählt)"), copy(`${knownText(decks.retrieval_date)} (${nf(decks.total)} files)`, `${knownText(decks.retrieval_date)} (${nf(decks.total)} Dateien)`)],
      [copy("Deck files: author's save date (not a retrieval date)", "Deck-Dateien: Speicherdatum des Autors (kein Abrufdatum)"), `${nf(decks.author_save_date_known)} / ${nf(decks.total)}`],
      [copy("License and access", "Lizenz und Zugang"), ss.licence_and_access === "nicht im Store erfasst (keine Spalte); weder frei noch offen belegt"
        ? copy("Not recorded in the store (no field). Free or open access has not been established.", "Nicht im Store erfasst (keine Spalte); weder frei noch offen belegt.")
        : knownText(ss.licence_and_access)],
    ]),
    h("p", { class: "rule" }, copy(
      `Date provenance: ${String(knownText(ss.snapshot_date_origin)).replace(/\bunbekannt\b/g, "unknown")}. Rows: ${knownText(ss.rows_in_store_origin)}.`,
      `Herkunft des Datums: ${knownText(ss.snapshot_date_origin)}. Zeilen: ${knownText(ss.rows_in_store_origin)}.`
    )),
    unknownTitles.length
      ? h("details", {}, h("summary", {}, copy(`Unknown date (${nf(unknownTitles.length)})`, `Datum unbekannt (${nf(unknownTitles.length)})`)), h("ul", {}, ...unknownTitles.map((title) => h("li", {}, title))))
      : null,
    rows.length
      ? h("details", {}, h("summary", {}, copy(`All sources (${nf(rows.length)})`, `Alle Quellen (${nf(rows.length)})`)), simpleTable([copy("Source", "Quelle"), copy("Data class", "Datenklasse"), copy("Rows in store", "Zeilen im Store"), copy("Retrieval date", "Abrufdatum"), copy("Age", "Alter"), copy("Address stored", "Adresse gespeichert")], rows))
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
      ? copy(`${nf(ic.files)} files (${StudioUI.num(ic.megabytes, 1)} MB)`, `${nf(ic.files)} Dateien (${StudioUI.num(ic.megabytes, 1)} MB)`)
      : copy("disabled", "deaktiviert");

  const ac = inv.access_status_counts || {};
  const stockOnly = Number(inv.verified_access_prohibited) || 0;
  const verifiedOpen = Number(sc.VERIFIED) - stockOnly;
  const verifiedText = Number.isFinite(verifiedOpen) ? nf(verifiedOpen) : nf(sc.VERIFIED);
  const summary = h("p", { class: "muted" },
    copy(`Registered sources: ${nf(inv.total_sources)} (Verified: ${verifiedText}, Existing data from sources that prohibit retrieval (owner decision #1557: existing data only, no new retrievals): ${nf(stockOnly)}, Under review: ${nf(sc.REVIEW)}, Unavailable: ${nf(sc.UNAVAILABLE)}) · Image cache: ${cacheText}`, `Registrierte Quellen: ${nf(inv.total_sources)} (Verifiziert: ${verifiedText}, Bestand aus Quelle mit Abrufverbot (Owner-Entscheid #1557, nur Bestand, keine neuen Abrufe): ${nf(stockOnly)}, In Prüfung: ${nf(sc.REVIEW)}, Nicht verfügbar: ${nf(sc.UNAVAILABLE)}) · Bild-Cache: ${cacheText}`));
  const accessLine = h("p", { class: "rule" },
    copy(`Automated retrieval per registry: allowed ${nf(ac.ok)}, allowed with conditions ${nf(ac.ok_with_conditions)}, unclear ${nf(ac.unclear)}, prohibited ${nf(ac.prohibited)}.`, `Automatisierter Abruf laut Register: erlaubt ${nf(ac.ok)}, mit Bedingungen ${nf(ac.ok_with_conditions)}, ungeklärt ${nf(ac.unclear)}, verboten ${nf(ac.prohibited)}.`));

  const layerRows = layers.map((item) => [
    StudioUI.sourceLayerLabel(item.layer) || "–",
    nf(item.sources),
    item.sources ? `${nf(item.dated)}/${nf(item.sources)}` : nf(item.dated),
    item.oldest || unknown("–"),
    item.newest || unknown("–"),
    item.undated_note === "Datum nicht im Store" ? copy("Date not recorded in the store", "Datum nicht im Store") : item.undated_note || "–",
  ]);

  const recentRows = recent.slice(0, 12).map((src) => [
    src.title || "–",
    src.data_class || "–",
    isUnknown(src.snapshot_date) ? unknown("–") : src.snapshot_date,
    src.imported_at ? String(src.imported_at).slice(0, 19).replace("T", " ") : "–",
  ]);

  const freshLine = fresh.total_sources !== undefined
    ? h("p", { class: "rule" },
        copy(`Freshness: ${nf(fresh.with_snapshot_date)}/${nf(fresh.total_sources)} sources with a snapshot date (oldest: ${fresh.oldest_snapshot || "–"}, newest: ${fresh.newest_snapshot || "–"}).`, `Frische: ${nf(fresh.with_snapshot_date)}/${nf(fresh.total_sources)} Quellen mit Snapshot-Datum (ältester: ${fresh.oldest_snapshot || "–"}, neuester: ${fresh.newest_snapshot || "–"}).`))
    : null;

  host.replaceChildren(...[
    h("h2", {}, copy("Source registry & freshness", "Quellen-Register & Frische")),
    summary,
    accessLine,
    layerRows.length
      ? simpleTable([copy("Layer / source", "Schicht / Quelle"), copy("Sources", "Quellen"), copy("Dated", "Mit Stand"), copy("Oldest", "Ältester"), copy("Newest", "Neuester"), copy("Note", "Hinweis")], layerRows)
      : h("p", { class: "muted" }, copy("No layer metadata available.", "Keine Schicht-Metadaten vorhanden.")),
    recentRows.length
      ? h("details", {}, h("summary", {}, copy(`Recent imports (${nf(recent.length)})`, `Letzte Importe (${nf(recent.length)})`)), simpleTable([copy("Source", "Quelle"), copy("Data class", "Datenklasse"), "Snapshot", copy("Imported (UTC)", "Importiert (UTC)")], recentRows))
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
    ? h("span", { class: "badge warn" }, copy(`stale (> ${nf(scry.stale_after_days)} days)`, `veraltet (> ${nf(scry.stale_after_days)} Tage)`))
    : scry.stale === false
      ? h("span", { class: "badge good" }, copy("current", "aktuell"))
      : unknown();

  host.replaceChildren(
    h("h2", {}, copy("Collection, Scryfall & import checks", "Sammlung, Scryfall & Import-Hygiene")),
    kvTable([
      [copy("Collection cards (identities)", "Sammlungskarten (Identitäten)"), nf(col.identities)],
      [copy("Inventory rows", "Inventarzeilen"), nf(col.inventory_rows)],
      [copy("Cards with an Oracle ID", "Karten mit Oracle-ID"), shareText(col.with_oracle_id)],
      [copy("Exact quantity known", "Exakte Stückzahl bekannt"), shareText(col.quantity_exact)],
      [copy("Quantity never verified", "Nie verifizierte Stückzahl"), shareText(col.never_verified)],
      [copy("Scryfall Oracle IDs in store", "Scryfall Oracle-IDs im Store"), nf(scry.oracle_ids)],
      [copy("Scryfall snapshot date", "Scryfall Snapshot-Datum"), h("span", {}, knownText(scry.snapshot_date), " ", staleNode)],
      [copy("Scryfall cards without an image", "Scryfall-Karten ohne Bild"), shareText(scry.without_image)],
      [copy("Official rulings (rows / cards)", "Offizielle Rulings (Zeilen / Karten)"), `${nf(rul.rows)} / ${nf(rul.cards_with_rulings)}`],
      [copy("Collection cards with a ruling", "Sammlungskarten mit Ruling"), shareText(rul.collection_cards_with_rulings)],
    ]),
    fbEntries.length
      ? h("div", { class: "section" },
          h("h3", {}, copy("Defensive field fallbacks (#1453)", "Defensive Feld-Fallbacks (#1453)")),
          simpleTable([copy("Fallback key", "Fallback-Schlüssel"), copy("Count", "Anzahl")], fbEntries.map(([k, v]) => [k, nf(v)])))
      : h("p", { class: "rule" }, copy("Defensive field fallbacks (#1453): 0 triggered.", "Defensive Feld-Fallbacks (#1453): 0 ausgelöst."))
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
      pairs.push([copy("Pool cards checked", "Poolkarten geprüft"), nf(roleAudit.pool_total)]);
      pairs.push([copy("With at least one role", "Mit mindestens einer Rolle"), `${nf(roleAudit.pool_tagged)}/${nf(roleAudit.pool_total)}`]);
      pairs.push([copy("Without a role", "Ohne jede Rolle"), `${nf(roleAudit.pool_untagged)}/${nf(roleAudit.pool_total)}`]);
    }
    const cbo = roleAudit.pool_claims_by_origin || roleAudit.claims_by_origin || {};
    for (const [originKey, count] of Object.entries(cbo)) {
      pairs.push([`Claims (${originKey})`, nf(count)]);
    }
    if (pairs.length) {
      auditNodes.push(
        h("h3", {}, copy("Role audit (Tagger vs. heuristic)", "Rollen-Abgleich (Tagger vs. Heuristik)")),
        kvTable(pairs)
      );
    }
  }

  host.replaceChildren(...[
    h("h2", {}, copy("Role & taxonomy health", "Rollen- & Taxonomie-Gesundheit")),
    kvTable([
      [copy("Vocabulary size", "Vokabular-Größe"), nf(roles.vocabulary)],
      [copy("Collection cards with at least one role", "Sammlungskarten mit mindestens einer Rolle"), shareText(roles.collection_with_any_role)],
      [copy("Collection cards without a role", "Sammlungskarten ohne Rolle"), shareText(roles.collection_without_any_role)],
      [copy("Collection cards with a Tagger-based role", "Sammlungskarten mit Tagger-basierter Rolle"), shareText(roles.collection_with_tagger_based_role)],
      [copy("Corpus decks with role counts", "Korpus-Decks mit Rollen-Zählung"), shareText(roles.corpus_decks_with_role_counts)],
      [copy("Role fingerprint", "Rollen-Fingerprint"), formatFingerprint(roles.fingerprint)],
    ]),
    originRows.length ? simpleTable([copy("Origin (role_origin)", "Herkunft (role_origin)"), "Claims", copy("Cards", "Karten")], originRows) : null,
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
    d.in_collection ? copy("yes", "ja") : copy("no", "nein"),
    d.pool ? copy(`${nf(d.pool.legal_cards)} (unknown legality: ${nf(d.pool.excluded_legality_unknown)})`, `${nf(d.pool.legal_cards)} (Legalität unbekannt: ${nf(d.pool.excluded_legality_unknown)})`) : "–",
    Array.isArray(d.signal_rate_alarms) && d.signal_rate_alarms.length
      ? h("span", { class: "badge warn" }, copy(`${nf(d.signal_rate_alarms.length)} alerts`, `${nf(d.signal_rate_alarms.length)} Alarme`))
      : h("span", { class: "badge good" }, copy("0 alerts", "0 Alarme")),
  ]);

  const gcTab = report.gc_band_crosstab || null;
  const gcNodes = [];
  if (gcTab && gcTab.rows && Array.isArray(gcTab.bracket_columns)) {
    const cols = gcTab.bracket_columns;
    const heads = [copy("Game Changer band", "Game-Changer-Band"), ...cols.map((c) => (c === "ohne_bracket" ? copy("No bracket", "Ohne Bracket") : c === "multiple" ? copy("Multiple brackets", "Mehrere Brackets") : c)), copy("Total (n/N)", "Gesamt (n/N)"), copy("Decks with unresolved cards (card count)", "Decks mit nicht zugeordneten Karten (Kartenanzahl)")];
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
      h("h3", {}, copy("Game Changer band (rule-derived, not a bracket) vs. declared bracket", "Game-Changer-Band (regelbasiert, kein Bracket) vs. deklarierter Bracket")),
      h("p", { class: "muted" }, copy(`${gcBandProvenance(gcTab)} A band is not a bracket: the official bracket rules include other criteria that are not checked here.`, `${gcBandProvenance(gcTab)} Ein Band ist kein Bracket: Die offiziellen Bracket-Regeln haben weitere Kriterien, die hier nicht geprüft werden.`)),
      gcTab.marking_status === "missing"
        ? h("p", { class: "badge warn" }, copy("No Game Changer markings are stored. Every deck is unknown, not zero Game Changers.", "Keine Game-Changer-Markierungen gespeichert. Das Band jedes Decks bleibt unbekannt und wird nicht als null Game Changer gezählt."))
        : gcTab.marking_status === "partial"
          ? h("p", { class: "muted" }, copy(`Markings are incomplete: ${nf(gcTab.game_changer_cards_unknown)} cards are unmarked. Decks with those cards have an unknown band.`, `Markierungen sind unvollständig: ${nf(gcTab.game_changer_cards_unknown)} Karten sind nicht markiert. Decks mit diesen Karten haben ein unbekanntes Band.`))
          : null,
      gcRows.length ? simpleTable(heads, gcRows) : null,
      originRows.length
        ? simpleTable([copy("Platform", "Plattform"), copy("Source of declared brackets", "Herkunft deklarierter Brackets"), copy("With bracket", "Mit Bracket"), copy("No bracket", "Ohne Bracket")], originRows)
        : null
    );
  }

  host.replaceChildren(...[
    h("h2", {}, copy("Corpus, universes & signal alerts", "Korpus, Universen & Signal-Alarme")),
    alarms.length
      ? h("div", { class: "section" },
          h("h3", {}, copy(`Active signal rate alerts (${nf(alarms.length)})`, `Aktive Signal-Alarme (${nf(alarms.length)})`)),
          h("ul", {}, ...alarms.map((a) => h("li", { class: "bad" }, signalRateAlert(a)))))
      : h("p", { class: "rule" }, copy("No active signal rate alerts (> 50% zero or missing).", "Keine aktiven Signal-Alarme (> 50 % null oder unbekannt).")),
    kvTable([
      [copy("Total corpus decks", "Korpus-Decks gesamt"), nf(corpus.decks)],
      [copy("Decks without card rows", "Decks ohne Kartenzeilen"), shareText(corpus.decks_without_card_rows)],
      [copy("Main deck size is not 99 cards", "Hauptdeck-Größe weicht von 99 Karten ab"), shareText(corpus.mainboard_not_99_cards)],
      [copy("Unknown date", "Datum unbekannt"), shareText(corpus.date_unknown)],
      [copy("Card rows without an Oracle ID", "Kartenzeilen ohne Oracle-ID"), shareText(corpus.card_rows_without_oracle_id)],
      [copy("Observation rows (observation)", "Beobachtungszeilen (observation)"), nf(obs.rows)],
      [copy("Observations without a timestamp", "Beobachtungen ohne Zeitstempel"), shareText(obs.time_unknown)],
      [copy("Observations without a denominator", "Beobachtungen ohne Nenner"), shareText(obs.denominator_missing)],
      [copy("Saved universe profiles", "Gespeicherte Universum-Profile"), copy(`${nf(uni.profiles)} (below minimum: ${nf(uni.below_min_universe)}/${nf(uni.entries)})`, `${nf(uni.profiles)} (unter Mindestgrenze: ${nf(uni.below_min_universe)}/${nf(uni.entries)})`)],
      [copy("Collection cards with unknown legality", "Sammlungskarten mit unbekannter Legalität"), nf(cmds.legality_unknown_in_collection)],
    ]),
    cohortRows.length ? simpleTable([copy("Corpus cohort", "Korpus-Kohorte"), "Decks"], cohortRows) : null,
    ...gcNodes,
    cmdRows.length ? simpleTable(["Commander", copy("In collection", "In Sammlung"), copy("Legal pool", "Legaler Pool"), copy("Alerts", "Alarme")], cmdRows) : null,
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
    [copy("Data report (CLI)", "Datenbericht (CLI)"), "commander-lab studio data-report"],
    [copy("Refresh Scryfall bulk data", "Scryfall-Bulkdaten aktualisieren"), "commander-lab studio import-scryfall --file <oracle-cards.jsonl>"],
    [copy("Check role audit", "Rollen-Abgleich prüfen"), "commander-lab studio roles-audit"],
  ];

  host.replaceChildren(...[
    h("h2", {}, copy(`Data layers for ${StudioCommander.shortName(commander)} & offline commands`, `Datenschichten für ${StudioCommander.shortName(commander)} & Offline-Befehle`)),
    layerRows.length
      ? simpleTable([copy("Layer", "Schicht"), copy("Rows", "Zeilen"), copy("Pool covered", "Pool abgedeckt"), "Status", copy("Import command", "Import-Befehl")], layerRows)
      : h("p", { class: "muted" }, copy("No layer overview is available for this commander.", "Keine Schichtübersicht für diesen Commander verfügbar.")),
    h("h3", {}, copy("Offline update commands (run on the owner's PC)", "Offline-Aktualisierung (auf dem Rechner des Owners ausführen)")),
    simpleTable([copy("Task", "Aufgabe"), copy("CLI command", "CLI-Befehl")], recipes.map(([label, cmd]) => [label, h("code", {}, cmd)])),
  ].filter(Boolean));
}

let loadTicket = 0;
function copy(en, de) {
  return typeof StudioLocale !== "undefined" && StudioLocale.language === "de" ? de : en;
}
async function loadAll() {
  const mine = ++loadTicket;
  const commander = $("commander-select").value || StudioCommander.current;
  const ctrls = [$("commander-select"), $("data-refresh")];
  StudioUI.setControlsBusy(ctrls, true);
  $("data-summary").replaceChildren(
    h("span", { class: "busy-inline" }, h("span", { class: "spinner", "aria-hidden": "true" }), copy(` Refreshing data health (${StudioCommander.shortName(commander)}) …`, ` Datenlage wird aktualisiert (${StudioCommander.shortName(commander)}) …`))
  );
  const sectionSpecs = [
    ["data-bridge", copy("Checking bridge qualification …", "Bridge-Qualifikation wird geprüft …")],
    ["data-sources", copy("Loading source layers & import status …", "Quellschichten & Importstand werden geladen …")],
    ["data-collection", copy("Counting collection inventory …", "Sammlungsbestand wird gezählt …")],
    ["data-roles", copy("Loading role coverage & audit …", "Rollenabdeckung & Rollen-Abgleich werden geladen …")],
    ["data-corpus", copy("Loading corpus, universes & signal alerts …", "Korpus, Universen & Signal-Alarme werden geladen …")],
    ["data-layers", copy("Loading data layers & offline commands …", "Datenschichten & Offline-Befehle werden geladen …")],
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
        title: copy("Could not load this section", "Abschnitt konnte nicht geladen werden"),
        sentence: copy("The Studio could not load the data for this section.", "Das Studio konnte die Daten für diesen Abschnitt nicht laden."),
        consequence: null,
      }, { retry: () => { void loadAll(); } }));
    } else {
      host.replaceChildren(h("p", { class: "warn" }, copy("Could not load this section.", "Abschnitt konnte nicht geladen werden.")));
    }
  };
  try {
    const statusP = StudioUI.request("/api/status");
    const reportP = StudioUI.request("/api/data-report");
    const layersP = StudioUI.request(`/api/layers?commander=${encodeURIComponent(commander)}`).catch(() => null);
    const auditP = StudioUI.request(`/api/roles/audit?commander=${encodeURIComponent(commander)}`).catch(() => null);

    // Each section renders once, as soon as its own requests answered (no second pass, which
    // would close the <details> already opened).
    const layersDone = layersP.then((layersPayload) => {
      if (mine !== loadTicket) return;
      stopSection("data-layers");
      renderLayersAndRecipes(commander, layersPayload);
    });

    const reportDone = reportP.then((report) => {
      if (mine !== loadTicket) return null;
      stopSection("data-bridge"); renderBridge(report);
      stopSection("data-collection"); renderCollection(report);
      stopSection("data-corpus"); renderCorpus(report);
      return Promise.allSettled([
        statusP.then((status) => {
          if (mine !== loadTicket) return;
          stopSection("data-sources"); renderSources(status, report);
        }),
        auditP.then((roleAudit) => {
          if (mine !== loadTicket) return;
          stopSection("data-roles"); renderRoles(report, roleAudit);
        }),
      ]).then((outcomes) => {
        const broken = outcomes.find((outcome) => outcome.status === "rejected");
        if (broken) throw broken.reason;
      });
    });

    // Settled, not all: a failed report must not show an error over a section still arriving.
    const failed = (await Promise.allSettled([layersDone, reportDone, statusP]))
      .find((outcome) => outcome.status === "rejected");
    if (mine !== loadTicket) return;
    if (failed) throw failed.reason;
    const report = await reportP;
    for (const id of [...sectionBusies.keys()]) stopSection(id);
    const alarmCount = Array.isArray(report.signal_rate_alarms) ? report.signal_rate_alarms.length : 0;
    const deckCount = (report.corpus || {}).decks;
    $("data-summary").textContent = copy(
      `As of ${report.generated_on || "–"} · Collection: ${nf((report.collection || {}).identities)} cards · Corpus: ${nf(deckCount)} ${deckCount === 1 ? "deck" : "decks"} · Alerts: ${nf(alarmCount)}`,
      `Stand ${report.generated_on || "–"} · Sammlung: ${nf((report.collection || {}).identities)} Karten · Korpus: ${nf(deckCount)} Decks · Alarme: ${nf(alarmCount)}`
    );
  } catch (err) {
    if (mine !== loadTicket) return;
    for (const id of [...sectionBusies.keys()]) showSectionError(id, err);
    $("data-summary").textContent = copy("Could not load data health.", "Datenlage konnte nicht geladen werden.");
    StudioUI.fail(copy("Could not load data health.", "Datenlage konnte nicht geladen werden."));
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

init().catch(() => StudioUI.fail(copy("Could not load data health.", "Datenlage konnte nicht geladen werden.")));
