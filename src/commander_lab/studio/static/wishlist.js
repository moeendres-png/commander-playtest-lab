"use strict";
// Wishlist (Zukauf) helpers and literal Oracle/Superfriends filters (Refs #1636, Refs #1187).
// Pure functions: objective collection counts and literal Oracle-text / type-line matching only.

const StudioWishlist = (() => {
  function lookupCard(poolMap, cardId) {
    if (!poolMap || !cardId) return null;
    if (typeof poolMap.get === "function") return poolMap.get(cardId) || null;
    return poolMap[cardId] || null;
  }

  function knownOwned(card) {
    if (!Number.isSafeInteger(card?.owned) || card.owned < 0) return null;
    if (card.in_collection === false && card.owned !== 0) return null;
    return card.owned;
  }

  function isUnowned(card) {
    return knownOwned(card) === 0;
  }

  // The deck row and its internal key are not display-name evidence.
  function purchaseName(card, id) {
    for (const value of [card?.name, card?.oracle_name]) {
      if (typeof value !== "string" || /[\u0000-\u001f\u007f-\u009f\u2028\u2029]/.test(value)) continue;
      const name = value.trim();
      if (/^(?:card|scryfall|oracle):/i.test(name) || /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(name)) continue;
      if (name && name !== String(id ?? "").trim()) return name;
    }
    return "";
  }

  function summarizeDeckOwnership(deckEntries, poolMap) {
    const byId = new Map();
    for (const entry of deckEntries || []) {
      if (!entry || !entry.card_id) continue;
      const quantity = Math.max(0, Number(entry.quantity || 0));
      if (!quantity) continue;
      const prev = byId.get(entry.card_id);
      if (prev) {
        prev.quantity += quantity;
      } else {
        byId.set(entry.card_id, {
          card_id: entry.card_id,
          quantity,
        });
      }
    }
    let total = 0;
    let owned = 0;
    let missing = 0;
    let unknown = 0;
    let unnamed = 0;
    const missingCards = [];
    for (const item of byId.values()) {
      const card = lookupCard(poolMap, item.card_id);
      const ownedCount = knownOwned(card);
      if (ownedCount === null) {
        total += item.quantity;
        unknown += item.quantity;
        continue;
      }
      const have = Math.min(item.quantity, ownedCount);
      const need = Math.max(0, item.quantity - ownedCount);
      total += item.quantity;
      owned += have;
      missing += need;
      if (need > 0) {
        const name = purchaseName(card, item.card_id);
        if (!name) {
          unnamed += need;
          continue;
        }
        missingCards.push({
          card_id: item.card_id,
          name,
          quantity: item.quantity,
          owned: ownedCount,
          missing: need,
        });
      }
    }
    missingCards.sort((a, b) => a.name.localeCompare(b.name));
    return { total, owned, missing, unknown, unnamed, missingCards };
  }

  function formatWishlistText(missingCards) {
    if (!Array.isArray(missingCards) || !missingCards.length) return "";
    const sorted = missingCards.map(item => ({...item, name: purchaseName(item, item?.card_id)}))
      .filter(item => item.name).sort((a, b) =>
      String(a.name || "").localeCompare(String(b.name || ""))
    );
    return sorted
      .filter((item) => Number(item.missing !== undefined ? item.missing : item.quantity || 0) > 0)
      .map((item) => {
        const count = Number(item.missing !== undefined ? item.missing : item.quantity || 1);
        return `${count} ${item.name}`;
      })
      .join("\n");
  }

  function oracleOf(card) {
    return String(card.oracle_text !== undefined ? card.oracle_text : card.text || "");
  }

  // The verb "counter" (counter target spell ...) is no counter on a permanent: it is taken
  // out of the text before the word is looked for (#1648).
  const COUNTER_VERB = /\bcounter (?:target|that|it\b|them\b|this|those|up to|another|all\b|each\b|a |an |the )/gi;

  function mentionsCounterOrLoyalty(card) {
    const rest = oracleOf(card).replace(COUNTER_VERB, " ");
    return /\bcounters?\b|\bloyalty\b/i.test(rest);
  }

  // A card that makes mana of all five colors, read from the public "produced mana" letters.
  function producesAllFiveColors(card) {
    const letters = String(card.produced_mana || "").toUpperCase();
    return ["W", "U", "B", "R", "G"].every((letter) => letters.includes(letter));
  }

  // The Scryfall tagger role "board_wipe": a public community label, not complete. A card
  // without role data is unknown, not "no board wipe"; it simply does not match here.
  function hasBoardWipeRole(card) {
    return Array.isArray(card.roles) && card.roles.includes("board_wipe");
  }

  function matchesSuperfriendsFilter(card, kind) {
    if (!card || !kind) return true;
    if (kind === "planeswalker") {
      return /planeswalker/i.test(String(card.type_line || ""));
    }
    if (kind === "proliferate") {
      return /proliferate/i.test(oracleOf(card));
    }
    if (kind === "counters") return mentionsCounterOrLoyalty(card);
    if (kind === "boardwipe") return hasBoardWipeRole(card);
    if (kind === "fixing5c") return producesAllFiveColors(card);
    if (kind === "missing") {
      return isUnowned(card);
    }
    return true;
  }

  // TAM-RICHTWERT-BEGIN (#1637, register entry "Preise für TAM", owner decisions 2026-11-21/22).
  // The only place of the Studio pages where price wording may stand. Prices only for the
  // commander TAM, only with the Zukauf mode on, only for cards not owned. The planning
  // functions are exactly: show, sum, sort and budget filter of the TAM purchase list, each
  // value labelled with its source and date. Nothing here feeds a suggestion, a cut/swap, a
  // rating or a figure; the copied wishlist text stays a plain card list. A missing value is
  // "unbekannt", never 0. Precedence: the Cardmarket price the Owner entered (not older than
  // 14 days) > Cardmarket price guide (lowest "low", no country/condition filter) > Scryfall
  // approximation (Cardmarket trend). The Cardmarket link only opens the Owner's own browser;
  // this page never loads a Cardmarket address itself.
  // Only BUILD opts into English; other callers and stored filter/value data stay as before.
  const copy = (en, de) => typeof StudioUI === "undefined" ? de : (StudioUI.workspaceText?.(en, de) ?? de);
  const TAM_COMMANDER = "Tam, the Possibility";
  const UNKNOWN = "unbekannt";
  const CM_CARD_BASE = "https://www.cardmarket.com/de/Magic/Cards/";
  const CM_SEARCH_BASE = "https://www.cardmarket.com/de/Magic/Products/Search?searchString=";
  // Filter values of the Owner's example link (sellerCountry=7, language=1,3, minCondition=3).
  // The other condition numbers follow Cardmarket's order and are not confirmed: marked
  // "Nummer unbelegt" wherever they are offered.
  const CM_COUNTRIES = { DE: ["7", "Deutschland"], alle: [null, "alle Länder"] };
  const CM_LANGUAGES = { EN: ["1", "Englisch"], DE: ["3", "Deutsch"] };
  const CM_CONDITIONS = { MT: ["1", "Mint"], NM: ["2", "Near Mint"], EX: ["3", "Excellent"], GD: ["4", "Good"], LP: ["5", "Light Played"], PL: ["6", "Played"] };
  const CM_DEFAULT = { country: "DE", languages: ["EN", "DE"], condition: "EX" };
  const COUNTRY_LABEL_EN = { DE: "Germany", alle: "All countries" };
  const LANGUAGE_LABEL_EN = { EN: "English", DE: "German" };
  const countryLabel = (code) => copy(COUNTRY_LABEL_EN[code], CM_COUNTRIES[code][1]);
  const languageLabel = (code) => copy(LANGUAGE_LABEL_EN[code], CM_LANGUAGES[code][1]);
  const unconfirmed = () => copy(" (filter number unverified)", " (Nummer unbelegt)");

  function tamPricesAllowed(commander, includeUnowned) {
    return commander === TAM_COMMANDER && includeUnowned === true;
  }

  function validCents(value) {
    return Number.isInteger(value) && value > 0 ? value : null;
  }

  // Integer cents as German euro text ("1.234,56 €"); anything else is "unbekannt".
  function formatEur(cents) {
    const value = validCents(cents);
    if (value === null) return UNKNOWN;
    const euros = String(Math.floor(value / 100)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    return `${euros},${String(value % 100).padStart(2, "0")} €`;
  }

  // German or plain input -> cents: "12", "12,5", "12.50", "1.000" (thousands), "1.234,56",
  // "10 €"; empty, zero or unreadable -> null (no filter; the view says when it could not read).
  function parseBudget(text) {
    let clean = String(text === undefined || text === null ? "" : text).trim().replace(/\s*€$/, "").replace(/\s/g, "");
    if (/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(clean)) clean = clean.replace(/\./g, "");
    clean = clean.replace(",", ".");
    if (!/^\d{1,7}(\.\d{1,2})?$/.test(clean)) return null;
    const [whole, part = ""] = clean.split(".");
    const cents = Number(whole) * 100 + Number((part + "00").slice(0, 2));
    return cents > 0 ? cents : null;
  }

  // --- Cardmarket link (opened by the Owner's browser only) ---------------------------------
  // Only filter values of the lists above; anything else falls back to the Owner's default.
  function cmFilters(raw) {
    const value = raw && typeof raw === "object" ? raw : {};
    const country = Object.prototype.hasOwnProperty.call(CM_COUNTRIES, value.country) ? value.country : CM_DEFAULT.country;
    const condition = Object.prototype.hasOwnProperty.call(CM_CONDITIONS, value.condition) ? value.condition : CM_DEFAULT.condition;
    const languages = Array.isArray(value.languages)
      ? Object.keys(CM_LANGUAGES).filter((code) => value.languages.includes(code))
      : [...CM_DEFAULT.languages];
    return { country, languages, condition };
  }

  function cmFilterCode(filters) {
    const f = cmFilters(filters);
    return `${f.country}/${f.condition}/${f.languages.join("+") || "alle"}`;
  }

  function cmFilterText(filters) {
    const f = cmFilters(filters);
    const languages = f.languages.map(languageLabel).join(", ") || copy("All languages", "alle");
    const codeNote = f.condition === "EX" ? "" : unconfirmed();
    const country = countryLabel(f.country);
    const condition = CM_CONDITIONS[f.condition][1];
    return copy(
      `Country: ${country} · Language: ${languages} · Minimum condition: ${condition}${codeNote}`,
      `Land: ${country} · Sprache: ${languages} · Mindestzustand: ${condition}${codeNote}`
    );
  }

  function cmQuery(filters) {
    const f = cmFilters(filters);
    const parts = [];
    if (CM_COUNTRIES[f.country][0]) parts.push(`sellerCountry=${CM_COUNTRIES[f.country][0]}`);
    if (f.languages.length) parts.push(`language=${f.languages.map((code) => CM_LANGUAGES[code][0]).join(",")}`);
    parts.push(`minCondition=${CM_CONDITIONS[f.condition][0]}`);
    return parts.join("&");
  }

  // Only a name whose address is certain gets the card page ("Rograkh, Son of Rohgahh" ->
  // Rograkh-Son-of-Rohgahh, "Urza's Saga" -> Urzas-Saga): ASCII words joined by a space, ", " or
  // a straight apostrophe. Everything else (//, colon, hyphen, digits, umlauts, Æ, curly quotes)
  // gets the Cardmarket search page instead of a guessed address.
  const CM_SAFE_NAME = /^[A-Za-z]+(?:(?:, | |')[A-Za-z]+)*$/;
  function cmSlug(name) {
    const text = String(name || "");
    return CM_SAFE_NAME.test(text) ? text.replace(/,/g, "").replace(/'/g, "").replace(/ /g, "-") : null;
  }

  function cmLink(name, filters) {
    const slug = cmSlug(name);
    // encoded like the server (Python quote): also ! ' ( ) *
    const query = encodeURIComponent(String(name || "")).replace(/[!'()*]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`);
    if (slug === null) return { url: CM_SEARCH_BASE + query, kind: "suche" };
    return { url: `${CM_CARD_BASE}${slug}?${cmQuery(filters)}`, kind: "karte" };
  }

  // --- rows -----------------------------------------------------------------------------------
  function deDate(iso) {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ""));
    return match ? `${match[3]}.${match[2]}.${match[1]}` : String(iso || "–");
  }

  function finishText(finish) {
    return finish === "foil" ? "Foil" : finish === "nonfoil" ? copy("Non-foil", "Nicht-Foil") : copy("Unknown finish", "Finish unbekannt");
  }

  // The filters an entry was read under, in full: a price read under DE/EX/alle never looks
  // like one read under DE/EX/EN+DE; every condition but EX carries "Nummer unbelegt".
  function cmShortCode(code) {
    const [country, condition, languages] = String(code || "").split("/");
    const where = country === "alle" ? copy("All countries", "alle Länder") : country || "?";
    const tongue = languages === "alle" ? copy("All languages", "alle Sprachen") : languages || copy("Unknown language", "Sprache ?");
    const codeNote = condition === "EX" ? "" : unconfirmed();
    return `${where}/${condition || "?"}/${tongue}${codeNote}`;
  }

  // One row per missing card. The value used for sum, sorting and filter (cents/basis): the
  // entered Cardmarket price when it is not stale, else the price guide "ab" value (or its trend
  // when it has no low), else the Scryfall approximation, else none.
  function tamPurchaseRows(missingCards, answer) {
    const byId = new Map(((answer && answer.cards) || []).map((item) => [item.card_id, item]));
    const guideLoaded = Boolean(answer && answer.guide_snapshot);
    // a price guide older than 14 days is shown, marked, and never used for sum/sort/filter
    const guideStale = guideLoaded && answer.guide_snapshot.stale !== false;
    const snapLoaded = Boolean(answer && answer.snapshot);
    // a Scryfall snapshot older than 14 days (or without explicit stale === false) is never counted
    const snapStale = !snapLoaded || answer.snapshot.stale !== false;
    return (missingCards || []).map((card) => {
      const item = byId.get(card.card_id);
      // a card the server did not answer (not in the stored deck list) is "absent", not unknown
      const status = !item ? "absent" : item.status === "owned" ? "owned" : item.status === "value" && validCents(item.eur_cents) !== null ? "value" : "unknown";
      const row = {
        card_id: card.card_id,
        name: String((item && item.name) || card.name || card.card_id),
        missing: Math.max(0, Number(card.missing || 0)),
        status,
        approx: status === "value" ? { cents: item.eur_cents, finish: item.finish || "", printing: item.printing || "" } : null,
        approxStale: snapStale,
        guide: null,
        guideStale,
        entered: null,
        stale: null,
        cents: null,
        basis: null,
      };
      if (status === "owned" || status === "absent") return row;
      const guide = guideLoaded && item.guide ? item.guide : null;
      if (guide && (validCents(guide.low_cents) !== null || validCents(guide.trend_cents) !== null)) {
        const winner = guide.trend_winner, printing = winner?.printing;
        const exactTrend = winner && winner.eur_cents === guide.trend_cents &&
          ["nonfoil", "foil"].includes(winner.finish) && Number.isSafeInteger(printing?.product_id) &&
          printing.product_id > 0 && typeof printing.set_code === "string" && typeof printing.collector_number === "string";
        row.guide = { low: validCents(guide.low_cents), trend: validCents(guide.trend_cents), finish: guide.low_finish || "", printing: guide.low_printing || "",
          ...(exactTrend ? {trendWinner: winner} : {}) };
      }
      const entered = item.entered;
      if (entered && validCents(entered.eur_cents) !== null) {
        const value = { cents: entered.eur_cents, date: entered.price_date, code: entered.filter_code, age: entered.age_days };
        if (entered.stale === false) row.entered = value;
        else row.stale = value;
      }
      if (row.entered) { row.cents = row.entered.cents; row.basis = "eingetragen"; }
      else if (row.guide?.trendWinner && !guideStale) { row.cents = row.guide.trend; row.basis = "preisfuehrer-trend"; }
      else if (row.guide && !guideStale && row.guide.low !== null) { row.cents = row.guide.low; row.basis = "preisfuehrer"; }
      else if (row.guide && !guideStale) { row.cents = row.guide.trend; row.basis = "preisfuehrer-trend"; }
      else if (row.approx && !snapStale) { row.cents = row.approx.cents; row.basis = "naeherung"; }
      return row;
    });
  }

  // Sorting of the purchase list only: by name, or by the value used; rows without a value
  // always come last, by name.
  function sortTamRows(rows, key) {
    const byName = (a, b) => a.name.localeCompare(b.name);
    const list = [...(rows || [])];
    if (key !== "price-asc" && key !== "price-desc") return list.sort(byName);
    const sign = key === "price-asc" ? 1 : -1;
    return list.sort((a, b) => {
      if (a.cents === null || b.cents === null) return (a.cents === null) - (b.cents === null) || byName(a, b);
      return sign * (a.cents - b.cents) || byName(a, b);
    });
  }

  // Budget filter: a per-card upper limit, nothing cumulative. Rows without a value (unknown,
  // owned or not in the saved deck) are hidden while the filter is on and counted apart.
  function filterTamBudget(rows, maxCents) {
    const limit = validCents(maxCents);
    if (limit === null) return { rows: [...(rows || [])], hiddenOver: 0, hiddenUnknown: 0, hiddenOwned: 0, hiddenAbsent: 0, active: false };
    let hiddenOver = 0;
    let hiddenUnknown = 0;
    let hiddenOwned = 0;
    let hiddenAbsent = 0;
    const kept = [];
    for (const row of rows || []) {
      if (row.status === "owned") hiddenOwned += 1;
      else if (row.status === "absent") hiddenAbsent += 1;
      else if (row.cents === null) hiddenUnknown += 1;
      else if (row.cents > limit) hiddenOver += 1;
      else kept.push(row);
    }
    return { rows: kept, hiddenOver, hiddenUnknown, hiddenOwned, hiddenAbsent, active: true };
  }

  // Sum of the shown rows (value x missing copies); null when no shown row has a value. Cards
  // already owned (in any printing) or not in the saved deck are counted apart: they carry no
  // value and are no gap.
  function summarizeTamRows(rows) {
    let sum = 0;
    let priced = 0;
    let owned = 0;
    let absent = 0;
    let stale = 0;
    const byBasis = { eingetragen: 0, preisfuehrer: 0, naeherung: 0 };
    for (const row of rows || []) {
      if (row.status === "owned") { owned += 1; continue; }
      if (row.status === "absent") { absent += 1; continue; }
      if (row.stale) stale += 1;
      if (row.cents === null) continue;
      priced += 1;
      byBasis[row.basis === "preisfuehrer-trend" ? "preisfuehrer" : row.basis] += 1;
      sum += row.cents * Math.max(1, row.missing);
    }
    const total = (rows || []).length - owned - absent;
    return { sumCents: priced ? sum : null, priced, without: total - priced, total, owned, absent, stale, entered: byBasis.eingetragen, guide: byBasis.preisfuehrer, approx: byBasis.naeherung };
  }

  function tamSumText(summary) {
    const sum = summary.sumCents === null ? copy("unknown", UNKNOWN) : formatEur(summary.sumCents);
    const parts = [
      copy(`Subtotal (entered price, else Cardmarket price guide, else estimate): ${sum}`, `Summe (eingetragen, sonst Cardmarket-Preisführer, sonst Näherung): ${sum}`),
      copy(`${summary.entered} of ${summary.total} card rows with an entered price`, `${summary.entered} von ${summary.total} Karten mit eingetragenem Preis`),
      copy(`${summary.guide} from the price guide`, `${summary.guide} Preisführer`),
      copy(`${summary.approx} estimated`, `${summary.approx} Näherung`),
      copy(`${summary.without} of ${summary.total} card rows without a price`, `${summary.without} von ${summary.total} Karten ohne Preis`),
    ];
    if (summary.stale) parts.push(copy(`${summary.stale} stale entries (older than 14 days) not counted`, `${summary.stale} veraltete Einträge (älter als 14 Tage) nicht gezählt`));
    if (summary.owned) parts.push(copy(`${summary.owned} owned (no price)`, `${summary.owned} im Besitz (kein Preis)`));
    if (summary.absent) parts.push(copy(`${summary.absent} not in the saved deck (no price)`, `${summary.absent} nicht im gespeicherten Deck (kein Preis)`));
    return parts.join(" · ");
  }

  // Localize only the known presentation notices from the price endpoint.
  // Any new source wording is shown verbatim rather than interpreted as provenance.
  const SOURCE_COPY = new Map([
    ["angegeben", "specified"],
    ["Dateiname", "filename"],
    ["niedrigster Wert aus prices.eur und prices.eur_foil über die spielbaren Papierdrucke dieser Karte in der Bulk-Datei (ohne Übergröße, digital, Gold-/Silberrand, Sammlerstücke, Token-Layouts); Finish und Druck des niedrigsten Werts stehen je Karte dabei",
      "The lowest value from prices.eur and prices.eur_foil across playable paper printings in the bulk file (excludes oversized, digital, gold- or silver-bordered, memorabilia and token-layout cards). Each card lists the finish and printing for that value"],
    ["Eingetragen: vom Owner auf Cardmarket mit seinen Filtern abgelesen; älter als 14 Tage gilt als veraltet und zählt nicht.",
      "Entered prices were read on Cardmarket using the selected filters. Entries older than 14 days are stale and are not counted."],
    ["Cardmarket ab (niedrigster Low-Wert, Foil oder Nicht-Foil) und Trend über alle spielbaren Drucke; ohne Filter Land/Sprache/Zustand: der Aufschlag für Deutschland, Englisch/Deutsch und Excellent ist ohne Angebotsdaten nicht belegbar. Ein Preisführer älter als 14 Tage gilt als veraltet und zählt nicht.",
      "Cardmarket starting price (lowest low value, foil or non-foil) and trend across all playable printings. No country, language or condition filters apply, so any premium for Germany, English or German cards in Excellent condition requires actual offer data. A guide older than 14 days is stale and is not counted."],
  ]);
  function sourceCopy(value) {
    if (/^Richtwert, kein [^:]+: kein Händlerangebot, nicht Deutschland, nicht Zustand EX\.$/.test(value)) {
      return copy("Price estimate, not an offer: not a seller's offer and not limited to Germany or Excellent condition.", value);
    }
    return copy(SOURCE_COPY.get(value) ?? value, value);
  }

  function sourceText(answer) {
    const lines = [];
    const guide = answer && answer.guide_snapshot;
    if (guide) {
      const date = deDate(guide.guide_date);
      const basis = sourceCopy(guide.date_basis);
      const stale = guide.stale !== false
        ? copy(" – stale (older than 14 days), not counted", " – veraltet (älter als 14 Tage), zählt nicht")
        : "";
      const checked = guide.name_check === true
        ? copy("names checked against the product list", "Namen mit der Produktliste geprüft")
        : copy("names not checked (no product list)", "Namen nicht geprüft (ohne Produktliste)");
      const mismatches = guide.name_mismatches
        ? copy(`, ${guide.name_mismatches} omitted because the name did not match`, `, ${guide.name_mismatches} wegen abweichendem Namen ausgelassen`)
        : "";
      lines.push(copy(
        `Cardmarket price guide: dated ${date} (${basis}), imported ${guide.imported_at}${stale}; ${guide.printings_matched} of ${guide.printings_known} printings matched, ${checked}${mismatches}. ${sourceCopy(answer.guide_notice)}`,
        `Cardmarket-Preisführer: Stand ${date} (${basis}), importiert ${guide.imported_at}${stale}; ${guide.printings_matched} von ${guide.printings_known} Drucken zugeordnet, ${checked}${mismatches}. ${answer.guide_notice}`
      ));
    } else {
      lines.push(copy(
        "No Cardmarket price guide imported. In a terminal, run: python -m commander_lab.studio import-cardmarket-priceguide.",
        "Kein Cardmarket-Preisführer importiert. Import im Terminal: python -m commander_lab.studio import-cardmarket-priceguide."
      ));
    }
    const snap = answer && answer.snapshot;
    const snapStaleText = snap && snap.stale !== false
      ? copy(" – stale (older than 14 days), not counted", " – veraltet (älter als 14 Tage), zählt nicht")
      : "";
    lines.push(snap
      ? copy(
          `Scryfall estimate (Cardmarket price guide, no Germany or Excellent filter), dated ${snap.bulk_date} (${sourceCopy(snap.date_basis)}), imported ${snap.imported_at}${snapStaleText}. ${sourceCopy(answer.notice)} Rule: ${sourceCopy(answer.rule)}.`,
          `Näherung aus Scryfall (Cardmarket-Preisführer, kein Filter Deutschland/Excellent), Stand ${snap.bulk_date} (${snap.date_basis}), importiert ${snap.imported_at}${snapStaleText}. ${answer.notice} Regel: ${answer.rule}.`
        )
      : copy(
          "No Scryfall snapshot imported, so no estimate is available. In a terminal, run: python -m commander_lab.studio import-tam-prices <Scryfall bulk file>.",
          "Kein Scryfall-Schnappschuss importiert: keine Näherung. Import im Terminal: python -m commander_lab.studio import-tam-prices <Scryfall-Bulk-Datei>."
        ));
    lines.push(`${sourceCopy((answer && answer.cardmarket_notice) || "")}`);
    return lines.filter(Boolean);
  }

  const stalePrefix = () => copy("Stale:", "veraltet:");
  const staleText = (text) => `${stalePrefix()} ${text}${copy(", older than 14 days, not counted", ", älter als 14 Tage, zählt nicht")}`;

  function enteredText(value, stale) {
    const date = deDate(value.date);
    const base = `Cardmarket ${cmShortCode(value.code)}: ${formatEur(value.cents)} (${copy("entered on", "eingetragen am")} ${date})`;
    return stale ? staleText(base) : base;
  }

  function guideText(guide, answer) {
    const date = answer && answer.guide_snapshot ? deDate(answer.guide_snapshot.guide_date) : "–";
    const print = guide.low !== null ? ` · ${guide.printing || copy("Unknown printing", "Druck ?")}, ${finishText(guide.finish)}` : "";
    const low = guide.low !== null
      ? `${copy("Cardmarket from", "Cardmarket ab")} ${formatEur(guide.low)}`
      : copy("Cardmarket starting price unknown", "Cardmarket ab unbekannt");
    const winner = guide.trendWinner, printing = winner?.printing;
    const winnerText = printing ? ` · ${printing.set_code.toUpperCase()} ${printing.collector_number}, ${finishText(winner.finish)}, ` +
      copy(`Product ${printing.product_id}`, `Produkt ${printing.product_id}`) : "";
    const trend = guide.trend !== null ? ` (${copy("trend", "Trend")} ${formatEur(guide.trend)}${winnerText})` : "";
    return copy(
      `${low}${trend} · no country, language or condition filters · dated ${date}${print}`,
      `${low}${trend} · ohne Filter Land/Sprache/Zustand · Stand ${date}${print}`
    );
  }

  function approxText(approx, answer) {
    const date = answer && answer.snapshot ? answer.snapshot.bulk_date : "–";
    const print = approx.printing || copy("Unknown printing", "Druck ?");
    const value = formatEur(approx.cents);
    const finish = finishText(approx.finish);
    return copy(
      `Scryfall estimate (Cardmarket price guide, no Germany or Excellent filter), dated ${date}: ${value} · ${print}, ${finish}`,
      `Näherung aus Scryfall (Cardmarket-Preisführer, kein Filter Deutschland/Excellent), Stand ${date}: ${value} · ${print}, ${finish}`
    );
  }

  // The lines of the value cell: the value used first, the other known values smaller.
  function cellLines(row, answer) {
    if (row.status === "owned") return { main: copy("Owned (no price)", "im Besitz (kein Preis)"), more: [] };
    if (row.status === "absent") return { main: copy("Not in the saved deck (no price)", "nicht im gespeicherten Deck (kein Preis)"), more: [] };
    const more = [];
    let main = copy("unknown", UNKNOWN);
    if (row.basis === "eingetragen") main = enteredText(row.entered, false);
    else if (row.basis === "preisfuehrer" || row.basis === "preisfuehrer-trend") main = guideText(row.guide, answer);
    else if (row.basis === "naeherung") main = approxText(row.approx, answer);
    if (row.stale) more.push(enteredText(row.stale, true));
    if (row.guide && row.guideStale) more.push(staleText(guideText(row.guide, answer)));
    else if (row.guide && row.basis === "eingetragen") more.push(guideText(row.guide, answer));
    if (row.approx && row.approxStale) more.push(staleText(approxText(row.approx, answer)));
    else if (row.approx && row.basis !== "naeherung") more.push(approxText(row.approx, answer));
    return { main, more };
  }

  function saveErrorText(error) {
    if (!copy(true, false)) return `nicht gespeichert: ${typeof StudioUI !== "undefined" ? StudioUI.germanError(error) : String(error)}`;
    const detail = error?.detail ?? error?.message ?? error;
    const known = [
      [/^Preis nicht lesbar:/, "Enter a price such as 12.50. Leave it blank or enter 0 to remove it."],
      [/^Datum nicht lesbar:/, "Enter the date as YYYY-MM-DD or DD.MM.YYYY."],
      [/^kein Kalenderdatum:/, "Enter a valid calendar date."],
      [/^Datum liegt in der Zukunft:/, "The date cannot be in the future."],
      [/^die Karte steht nicht in der Deckliste/, "This card is not in this deck variant."],
      [/^die Karte ist im Besitz/, "This card is owned and does not have a purchase price."],
      [/^unbekannte Karte$/, "This card could not be found."],
      [/^Preise nur für ein Deck/, "Prices are only available for a deck with Tam as its commander."],
    ];
    const translated = typeof detail === "string" ? known.find(([pattern]) => pattern.test(detail))?.[1] : null;
    return `Not saved: ${translated ?? StudioUI.englishError?.(error) ?? "Could not save this price."}`;
  }

  function todayIso() {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  }

  function centsInput(cents) {
    const value = validCents(cents);
    return value === null ? "" : `${Math.floor(value / 100)},${String(value % 100).padStart(2, "0")}`;
  }

  // Manual entries are shared across decks. Serialize each write and its fresh read across
  // purchase views on this page, including a dialog reopened while writes are pending.
  let tamSaveTail = null;
  function enqueueTamSave(run) {
    const job = tamSaveTail ? tamSaveTail.then(run, run) : run();
    tamSaveTail = job;
    const release = () => { if (tamSaveTail === job) tamSaveTail = null; };
    job.then(release, release);
  }
  async function settleTamSaves() {
    while (tamSaveTail) await tamSaveTail.catch(() => {});
  }

  // The TAM purchase list view; h is the page's element helper. view.onSave(cardId, price,
  // date, filterCode) stores an entered price and resolves to the new answer; view.onFilters
  // keeps the chosen Cardmarket filters. Re-renders only its result part.
  function tamPurchaseView(h, answer, missingCards, view) {
    const state = view || {};
    state.sort = state.sort || "name";
    state.budget = state.budget || "";
    state.filters = cmFilters(state.filters);
    let current = answer;
    let rows = tamPurchaseRows(missingCards, current);
    const budgetStatus = h("p", { class: "visually-hidden", role: "status", lang: "en" });
    const results = h("div", { id: "tam-zukauf-results" });
    const source = h("div", { id: "tam-zukauf-source" });
    const filterLabel = h("p", { class: "note", id: "tam-zukauf-filter-text" });
    const drawSource = () => source.replaceChildren(...sourceText(current).map((line) => h("p", { class: "note" }, line)));
    const editCells = new Map();
    const pending = new Map();
    const saveErrors = new Map();
    const errorSummary = h("div", { class: "note tam-save-errors" });
    const drawSaveErrors = () => {
      errorSummary.replaceChildren(...[...saveErrors.values()].map(({ name, detail }) =>
        h("p", {}, `${name}: ${detail} ${copy("If the row is hidden, clear the budget filter to reach it.", "Falls die Zeile ausgeblendet ist, lösche den Budgetfilter.")}`)));
    };
    const saveStatus = h("p", { class: "visually-hidden", role: "status" });
    const saved = () => copy("Saved.", "Gespeichert.");
    const confirmRefreshedRows = (answer) => {
      if (!saveErrors.size || !Array.isArray(answer?.cards)) return;
      const refreshed = new Set(answer.cards.map((card) => card.card_id));
      let changed = false;
      for (const [cardId, failed] of saveErrors) {
        if (!failed.refreshOnly || !refreshed.has(cardId)) continue;
        failed.message.replaceChildren(saved());
        saveErrors.delete(cardId);
        changed = true;
      }
      if (changed) drawSaveErrors();
    };
    const save = (row, priceInput, dateInput, message) => {
      if (typeof state.onSave !== "function") return;
      const ticket = {};
      const args = [row.card_id, priceInput.value, dateInput.value, cmFilterCode(state.filters)];
      pending.set(row.card_id, ticket);
      if (saveErrors.delete(row.card_id)) drawSaveErrors();
      const feedback = (text) => {
        if (pending.get(row.card_id) !== ticket) return;
        message.replaceChildren(text);
        saveStatus.replaceChildren(`${row.name}: ${text}`);
      };
      const saving = copy("Saving …", "speichert …");
      feedback(tamSaveTail ? copy("Save queued.", "Speichern wartet.") : saving);
      const run = async () => {
        feedback(saving);
        try {
          const next = await state.onSave(...args);
          current = next;
          rows = tamPurchaseRows(missingCards, current);
          drawSource();
          draw();
          confirmRefreshedRows(next);
          feedback(saved());
        } catch (error) {
          const refreshOnly = error?.tamRefreshFailed === true;
          const detail = refreshOnly ? copy(
            "The price was saved, but the list could not be refreshed. Reopen this list to update it.",
            "Der Preis wurde gespeichert, aber die Liste konnte nicht aktualisiert werden. Öffne sie erneut."
          ) : saveErrorText(error);
          if (pending.get(row.card_id) === ticket) {
            saveErrors.set(row.card_id, { name: row.name, detail, refreshOnly, message });
            drawSaveErrors();
          }
          feedback(detail);
        } finally {
          if (pending.get(row.card_id) === ticket) pending.delete(row.card_id);
        }
      };
      enqueueTamSave(run);
    };
    const editCell = (row) => {
      if (row.status === "owned" || row.status === "absent") return h("td", {}, "–");
      if (editCells.has(row.card_id)) return editCells.get(row.card_id);
      const known = row.entered || row.stale;
      const priceInput = h("input", { type: "text", inputmode: "decimal", class: "tam-cm-price", value: known ? centsInput(known.cents) : "", placeholder: copy("e.g. 12.50", "z. B. 12,50"), "aria-label": copy(`Cardmarket price in euros for ${row.name} (blank or 0: unknown)`, `Cardmarket-Preis in Euro für ${row.name} (leer oder 0: unbekannt)`) });
      const dateInput = h("input", { type: "date", class: "tam-cm-date", value: todayIso(), "aria-label": copy(`Date the price for ${row.name} was observed`, `Datum des abgelesenen Preises für ${row.name}`) });
      const message = h("span", { class: "note tam-cm-message" });
      const cell = h("td", {}, priceInput, " ", dateInput, " ",
        h("button", { type: "button", class: "small tam-cm-save", onclick: () => save(row, priceInput, dateInput, message) }, copy("Save", "Speichern")), " ", message);
      editCells.set(row.card_id, cell);
      return cell;
    };
    const linkCell = (row) => {
      if (row.status === "owned" || row.status === "absent") return h("td", {}, "–");
      const link = cmLink(row.name, state.filters);
      return h("td", {}, h("a", { href: link.url, target: "_blank", rel: "noopener noreferrer", referrerpolicy: "no-referrer", class: "tam-cm-link", dataset: { kind: link.kind } },
        link.kind === "karte" ? "Cardmarket ↗" : copy("Search Cardmarket ↗ (choose filters there)", "Cardmarket-Suche ↗ (Filter dort wählen)")));
    };
    const draw = () => {
      filterLabel.replaceChildren(cmFilterText(state.filters));
      const oldWrap = results.querySelector?.(".table-wrap");
      const scrollLeft = oldWrap?.scrollLeft ?? 0;
      const scrollTop = oldWrap?.scrollTop ?? 0;
      const active = state.activeElement?.();
      const focused = active && results.contains(active) ? active : null;
      const focusedLinkCard = focused?.matches(".tam-cm-link")
        ? focused.closest("tr")?.dataset.cardId : null;
      const budgetText = String(state.budget || "").trim();
      const limit = parseBudget(budgetText);
      const filtered = filterTamBudget(rows, limit);
      const absent = rows.filter((row) => row.status === "absent").length;
      const unreadable = budgetText !== "" && !(limit > 0);
      const shown = sortTamRows(filtered.rows, state.sort);
      const summary = summarizeTamRows(shown);
      const filterNote = unreadable ? "Invalid budget. Filter off. " : filtered.active ? "" : "Filter off. ";
      const coverage = `Showing ${shown.length} of ${rows.length} card rows.`;
      const subtotal = summary.sumCents === null ? "unknown" : formatEur(summary.sumCents);
      const message = `${filterNote}${coverage} Known subtotal: ${subtotal}.`;
      if (budgetStatus.textContent !== message) budgetStatus.replaceChildren(message);
      results.replaceChildren(
        h("p", { id: "tam-zukauf-sum" },
          filtered.active ? `${coverage} ` : "",
          h("b", {}, tamSumText(summary))),
        unreadable
          ? h("p", { class: "note", id: "tam-zukauf-budget-invalid" }, copy(`Invalid budget “${budgetText}”. Try 10, 12.50, or 1000. Filter off.`, `Budget „${budgetText}“ nicht lesbar (Beispiele: 10, 12,50, 1.000): Filter aus.`))
          : "",
        absent
          ? h("p", { class: "note", id: "tam-zukauf-absent" }, copy(`${absent} card rows are not in the saved deck and have no price. Save the deck first.`, `${absent} Karten stehen nicht in der gespeicherten Deckliste und haben keinen Preis; erst speichern.`))
          : "",
        filtered.active
          ? h("p", { class: "note", id: "tam-zukauf-hidden" }, copy(
            `Budget filter hid ${filtered.hiddenOver} rows over budget, ${filtered.hiddenUnknown} ${filtered.hiddenUnknown === 1 ? "row" : "rows"} without a price${filtered.hiddenAbsent ? `, ${filtered.hiddenAbsent} not in the saved deck` : ""} and ${filtered.hiddenOwned} owned.`,
            `Budgetfilter: ${filtered.hiddenOver} Karten über dem Höchstwert, ${filtered.hiddenUnknown} Karten ohne Preis${filtered.hiddenAbsent ? `, ${filtered.hiddenAbsent} nicht im gespeicherten Deck` : ""} und ${filtered.hiddenOwned} im Besitz ausgeblendet.`
          ))
          : "",
        h("div", { class: "table-wrap" },
          h("table", { id: "tam-zukauf-table" },
            h("thead", {}, h("tr", {}, h("th", {}, copy("Card", "Karte")), h("th", { class: "num" }, copy("Missing", "fehlend")), h("th", {}, copy("Price per card (source and date)", "Preis je Karte (Quelle, Stand)")), h("th", {}, copy("Enter Cardmarket price", "Cardmarket-Preis eintragen")), h("th", {}, "Link"))),
            h("tbody", {}, shown.map((row) => {
              const lines = cellLines(row, current);
              return h("tr", { dataset: { status: row.status, basis: row.basis || "", cardId: row.card_id } },
                h("td", {}, row.name),
                h("td", { class: "num" }, String(row.missing)),
                h("td", { class: "tam-cm-value" }, h("span", { class: "tam-cm-main" }, lines.main),
                  ...lines.more.map((line) => h("small", { class: line.startsWith(stalePrefix()) ? "tam-cm-stale" : "tam-cm-more" }, line))),
                editCell(row),
                linkCell(row));
            })))));
      const wrap = results.querySelector?.(".table-wrap");
      if (wrap) {
        wrap.scrollLeft = scrollLeft;
        wrap.scrollTop = scrollTop;
      }
      if (focused && state.activeElement?.() !== focused) {
        const replacement = focusedLinkCard
          ? Array.from(results.querySelectorAll("tr[data-card-id]"))
            .find((row) => row.dataset.cardId === focusedLinkCard)?.querySelector(".tam-cm-link")
          : null;
        (results.contains(focused) ? focused : replacement || budgetInput).focus({ preventScroll: true });
      }
    };
    const keep = () => { if (typeof state.onFilters === "function") state.onFilters(state.filters); draw(); };
    const countrySelect = h("select", { id: "tam-cm-country", "aria-label": copy("Cardmarket country filter", "Cardmarket-Filter Land"), onchange: (event) => { state.filters = cmFilters({ ...state.filters, country: event.target.value }); keep(); } },
      ...Object.keys(CM_COUNTRIES).map((code) => h("option", { value: code, selected: state.filters.country === code }, countryLabel(code))));
    const conditionSelect = h("select", { id: "tam-cm-condition", "aria-label": copy("Minimum Cardmarket condition", "Cardmarket-Filter Mindestzustand"), onchange: (event) => { state.filters = cmFilters({ ...state.filters, condition: event.target.value }); keep(); } },
      ...Object.entries(CM_CONDITIONS).map(([code, [, label]]) => h("option", { value: code, selected: state.filters.condition === code }, code === "EX" ? label : `${label}${unconfirmed()}`)));
    const languageBoxes = Object.keys(CM_LANGUAGES).map((code) => h("label", {},
      h("input", { type: "checkbox", class: "tam-cm-language", value: code, checked: state.filters.languages.includes(code), onchange: (event) => {
        const chosen = new Set(state.filters.languages);
        if (event.target.checked) chosen.add(code); else chosen.delete(code);
        state.filters = cmFilters({ ...state.filters, languages: [...chosen] });
        keep();
      } }), ` ${languageLabel(code)}`));
    const sortSelect = h("select", { id: "tam-zukauf-sort", "aria-label": copy("Sort purchase list", "Sortierung der Zukauf-Liste"), onchange: (event) => { state.sort = event.target.value; draw(); } },
      h("option", { value: "name", selected: state.sort === "name" }, "Name"),
      h("option", { value: "price-asc", selected: state.sort === "price-asc" }, copy("Price: low to high", "Preis aufsteigend")),
      h("option", { value: "price-desc", selected: state.sort === "price-desc" }, copy("Price: high to low", "Preis absteigend")));
    const budgetInput = h("input", { type: "text", id: "tam-zukauf-budget", inputmode: "decimal", value: state.budget, placeholder: copy("e.g. 10", "z. B. 10"), "aria-label": copy("Maximum budget per card in euros", "Budget je Karte in Euro (Höchstwert)"), oninput: (event) => { state.budget = event.target.value; draw(); } });
    drawSource();
    draw();
    return h("div", { id: "tam-zukauf" },
      h("h2", {}, copy(`TAM purchase list (${rows.length} card ${rows.length === 1 ? "row" : "rows"})`, `Zukauf-Liste TAM mit Preisen (${rows.length} Karten)`)),
      source,
      h("div", { class: "actions", id: "tam-cm-filters" },
        h("label", {}, copy("Cardmarket country filter ", "Cardmarket-Filter Land "), countrySelect),
        h("span", {}, copy("Language ", "Sprache "), ...languageBoxes),
        h("label", {}, copy("Minimum condition ", "Mindestzustand "), conditionSelect)),
      filterLabel,
      h("div", { class: "actions" },
        h("label", {}, copy("Sort by ", "Sortierung "), sortSelect),
        h("label", {}, copy("Maximum budget per card (€) ", "Budget je Karte (€, Höchstwert) "), budgetInput)),
      budgetStatus, saveStatus, errorSummary, results);
  }

  const CHULANE_COMMANDER = "Chulane, Teller of Tales";
  const CHULANE_CREATURE_CAP_CENTS = 500;
  const CHULANE_OTHER_CAP_CENTS = 200;

  function chulaneBudgetAllowed(commander, includeUnowned) {
    return commander === CHULANE_COMMANDER && includeUnowned === true;
  }

  function chulaneBudgetCapCents(typeLine) {
    const front = String(typeLine || "").split("//", 1)[0].trim();
    if (!front) return null;
    return /\bcreature\b/i.test(front) ? CHULANE_CREATURE_CAP_CENTS : CHULANE_OTHER_CAP_CENTS;
  }

  function chulanePurchaseRows(missingCards, answer) {
    const base = tamPurchaseRows(missingCards, answer);
    const snapStale = answer?.snapshot?.stale !== false;
    const byId = new Map((answer?.cards || []).map((item) => [item.card_id, item]));
    return base.map((row) => {
      const item = byId.get(row.card_id);
      const typeLine = String(item?.type_line || "").trim();
      const serverCap = validCents(item?.budget_cap_cents);
      const capCents = serverCap !== null ? serverCap : chulaneBudgetCapCents(typeLine);
      let cents = row.cents;
      let basis = row.basis;
      let staleApprox = false;
      if (basis === "naeherung" && snapStale) {
        cents = null;
        basis = null;
        staleApprox = true;
      }
      const withinBudget = row.status === "owned" || row.status === "absent"
        ? null
        : (cents !== null && capCents !== null ? cents <= capCents : null);
      return { ...row, typeLine, capCents, cents, basis, staleApprox, withinBudget };
    });
  }

  function filterChulaneBudget(rows, active) {
    if (active === false) {
      return { rows: [...(rows || [])], hiddenOver: 0, hiddenUnknown: 0, hiddenOwned: 0, hiddenAbsent: 0, active: false };
    }
    let hiddenOver = 0;
    let hiddenUnknown = 0;
    let hiddenOwned = 0;
    let hiddenAbsent = 0;
    const kept = [];
    for (const row of rows || []) {
      if (row.status === "owned") hiddenOwned += 1;
      else if (row.status === "absent") hiddenAbsent += 1;
      else if (row.cents === null || row.capCents === null) hiddenUnknown += 1;
      else if (row.cents > row.capCents) hiddenOver += 1;
      else kept.push(row);
    }
    return { rows: kept, hiddenOver, hiddenUnknown, hiddenOwned, hiddenAbsent, active: true };
  }

  function chulanePurchaseView(h, answer, missingCards, viewState) {
    const state = viewState || { sort: "price-asc", capOnly: true };
    if (state.capOnly === undefined) state.capOnly = true;
    if (!state.sort) state.sort = "price-asc";
    const rows = chulanePurchaseRows(missingCards, answer);
    const snap = answer?.snapshot;
    const guideSnap = answer?.guide_snapshot;
    const snapStale = Boolean(snap) && snap.stale !== false;
    const guideStale = Boolean(guideSnap) && guideSnap.stale !== false;
    const results = h("div", { id: "chulane-zukauf-results" });
    const statusLine = h("div", { class: "note", id: "chulane-zukauf-status" });
    const sourceText = [
      copy("Chulane purchase budget: creatures <= 5.00 €, all other types <= 2.00 €. Owned cards are usable regardless of price. Unknown or stale (> 14 days) prices are never free.",
        "Chulane-Zukauf-Budget: Kreaturen max. 5,00 €, alles andere max. 2,00 €. Besitzkarten sind unabhängig vom Preis nutzbar. Unbekannte oder veraltete (> 14 Tage) Preise gelten nie als kostenlos."),
      guideSnap
        ? copy(`Cardmarket price guide: ${guideSnap.guide_date}${guideStale ? " (stale, > 14 days — not counted)" : ""}.`,
          `Cardmarket-Preisführer: ${deDate(guideSnap.guide_date)}${guideStale ? " (veraltet, > 14 Tage — nicht gezählt)" : ""}.`)
        : copy("Cardmarket price guide: none imported.", "Cardmarket-Preisführer: keiner importiert."),
      snap
        ? copy(`Scryfall snapshot: ${snap.bulk_date}${snapStale ? " (stale, > 14 days — not counted)" : ""}.`,
          `Scryfall-Abzug: ${deDate(snap.bulk_date)}${snapStale ? " (veraltet, > 14 Tage — nicht gezählt)" : ""}.`)
        : copy("Scryfall snapshot: none imported.", "Scryfall-Abzug: keiner importiert."),
    ].join(" ");
    const capText = (row) => (row.capCents === null ? copy("unknown", UNKNOWN) : formatEur(row.capCents));
    const valueText = (row) => {
      if (row.status === "owned") return copy("owned (no price)", "im Besitz (kein Preis)");
      if (row.status === "absent") return copy("not in saved deck", "nicht im gespeicherten Deck");
      if (row.cents === null) {
        return row.staleApprox || (Boolean(row.guide) && guideStale)
          ? copy("unknown (stale)", "unbekannt (veraltet)")
          : copy("unknown", UNKNOWN);
      }
      const base = formatEur(row.cents);
      const print = row.basis === "naeherung"
        ? row.approx
        : (row.basis === "preisfuehrer-trend" && row.guide?.trendWinner ? row.guide.trendWinner : row.guide);
      const printingText = typeof print?.printing === "string"
        ? print.printing
        : (print?.printing && typeof print.printing === "object"
          ? [String(print.printing.set_code || "").toUpperCase(), String(print.printing.collector_number || "")].filter(Boolean).join(" ")
          : "");
      const details = [print?.finish, printingText].filter(Boolean).join(" · ");
      return details ? `${base} (${details})` : base;
    };
    const draw = () => {
      const filtered = filterChulaneBudget(rows, state.capOnly);
      const shown = sortTamRows(filtered.rows, state.sort);
      const summary = summarizeTamRows(shown);
      const parts = [tamSumText(summary)];
      if (filtered.active) {
        parts.push(copy(
          `Budget cap active: ${shown.length} shown, ${filtered.hiddenOver} over cap, ${filtered.hiddenUnknown} unknown/stale hidden`,
          `Budgetgrenze aktiv: ${shown.length} gezeigt, ${filtered.hiddenOver} über Limit, ${filtered.hiddenUnknown} unbekannt/veraltet ausgeblendet`,
        ));
      }
      statusLine.textContent = parts.join(" · ");
      results.replaceChildren(
        shown.length
          ? h("div", { class: "table-wrap" },
            h("table", { class: "tbl" },
              h("thead", {}, h("tr", {},
                h("th", {}, copy("Card", "Karte")),
                h("th", {}, copy("Type", "Typ")),
                h("th", {}, copy("Cap", "Limit")),
                h("th", {}, copy("Guide value (printing / finish)", "Richtwert (Druck / Finish)")),
                h("th", {}, copy("Qty", "Anz.")))),
              h("tbody", {}, ...shown.map((row) => h("tr", { "data-card-id": row.card_id },
                h("td", {}, row.name),
                h("td", {}, row.typeLine || copy("unknown", UNKNOWN)),
                h("td", {}, capText(row)),
                h("td", {}, valueText(row)),
                h("td", {}, String(row.missing)))))))
          : h("p", { class: "note" }, copy("No cards match the active Chulane budget filter.", "Keine Karten passen zum aktiven Chulane-Budgetfilter.")),
      );
    };
    const capCheck = h("input", {
      type: "checkbox",
      id: "chulane-zukauf-cap",
      checked: state.capOnly,
      onchange: (event) => { state.capOnly = Boolean(event.target.checked); draw(); },
    });
    const sortSelect = h("select", {
      id: "chulane-zukauf-sort",
      "aria-label": copy("Sort Chulane purchase list", "Sortierung der Chulane-Zukauf-Liste"),
      onchange: (event) => { state.sort = event.target.value; draw(); },
    },
    h("option", { value: "price-asc", selected: state.sort === "price-asc" }, copy("Price: low to high", "Preis aufsteigend")),
    h("option", { value: "price-desc", selected: state.sort === "price-desc" }, copy("Price: high to low", "Preis absteigend")),
    h("option", { value: "name", selected: state.sort === "name" }, "Name"));
    draw();
    return h("div", { id: "chulane-zukauf" },
      h("h2", {}, copy(`Chulane purchase budget (${rows.length} card ${rows.length === 1 ? "row" : "rows"})`, `Chulane-Zukauf-Budget (${rows.length} ${rows.length === 1 ? "Karte" : "Karten"})`)),
      h("p", { class: "note" }, sourceText),
      h("div", { class: "actions" },
        h("label", {}, capCheck, " ", copy("Only within cap (Creatures <= 5 €, other <= 2 €)", "Nur im Limit (Kreaturen max. 5 €, sonst max. 2 €)")),
        h("label", {}, copy("Sort by ", "Sortierung "), sortSelect)),
      statusLine,
      results);
  }
  // TAM-RICHTWERT-END

  return {
    isUnowned,
    summarizeDeckOwnership,
    formatWishlistText,
    matchesSuperfriendsFilter,
    tamPricesAllowed,
    chulaneBudgetAllowed,
    chulaneBudgetCapCents,
    chulanePurchaseRows,
    filterChulaneBudget,
    chulanePurchaseView,
    formatEur,
    parseBudget,
    tamPurchaseRows,
    sortTamRows,
    filterTamBudget,
    summarizeTamRows,
    tamSumText,
    tamPurchaseView,
    settleTamSaves,
    cmFilters,
    cmFilterCode,
    cmFilterText,
    cmShortCode,
    cmSlug,
    cmLink,
  };
})();
if (typeof module !== "undefined") module.exports = StudioWishlist;
