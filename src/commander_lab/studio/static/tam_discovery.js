"use strict";
// Optional native panel. The existing Tam dialog supplies scope, lifecycle and actions.
const StudioTamDiscovery = (() => {
  const copy = (en, de) => typeof StudioLocale === "undefined" ? en : StudioLocale.text(en, de);
  const busy = () => copy("The Studio store is busy. Try again.", "Der Studio-Speicher ist beschäftigt. Versuche es erneut.");
  const groups = [
    ["planeswalkers", "Planeswalkers", "Planeswalker"],
    ["lands", "Lands", "Länder"],
    ["support", "Support", "Unterstützung"],
    ["catalog", "All Legal Cards", "Alle legalen Karten"],
  ];
  const facets = [
    ["all", "All", "Alle"],
    ["guide", "Guide picks", "Guide-Empfehlungen"],
    ["studied", "Observed usage", "Beobachtete Inklusion"],
    ["multiplayer", "Multiplayer wording", "Mehrspieler im Regeltext"],
  ];
  const jobs = {
    walker_cast_only: ["Fixes walker spells only", "Farbfixierung nur für Walker-Sprüche"],
    legendary_cast_only: ["Fixes legendary spells only", "Farbfixierung nur für legendäre Sprüche"],
    tam_symbol: ["Supplies a colour for Tam’s activation", "Liefert eine Farbe für Tams Aktivierung"],
    conditional_symbol: ["Activation colours depend on the board", "Aktivierungsfarben hängen vom Spielfeld ab"],
    delayed_fixing: ["Fetches a tapped mana source", "Sucht eine getappte Manaquelle"],
    self_combat: ["Attack limit protects this walker only", "Angriffsgrenze schützt nur diesen Walker"],
    team_combat: ["Restricts attacks against your walkers", "Beschränkt Angriffe auf deine Walker"],
    blocker_now: ["Makes blockers with a loyalty activation", "Blocker per Loyalitätsfähigkeit"],
    blocker_later: ["Blocker requires a later spell", "Blocker braucht einen weiteren Spruch"],
    wipe_response: ["Shelters permanents before a wipe", "Schützt vor einer Massenentfernung"],
    grave_rebuild: ["Recovers resources from the graveyard", "Wiederaufbau aus dem Friedhof"],
    opponent_turns: ["Opportunities on other players’ turns", "Weitere Gelegenheiten in fremden Zügen"],
    board_density: ["Depends on creature count, not seats", "Hängt von Kreaturenzahl ab, nicht von Sitzen"],
  };
  const jobLabels = values => (Array.isArray(values) ? values : [])
    .filter(key => Object.hasOwn(jobs, key)).map(key => copy(...jobs[key]));
  const roles = {
    fixing: ["Colour fixing (general use)", "Farbfixierung (allgemein nutzbar)"],
    conditional_fixing: ["Conditional colour fixing", "Bedingte Farbfixierung"],
    restricted_fixing: ["Restricted colour fixing", "Eingeschränkte Farbfixierung"],
    red_mana: ["Red mana only", "Nur rotes Mana"],
    colorless_mana: ["Colourless mana", "Farbloses Mana"],
    protection: ["Protection", "Schutz"],
    recovery: ["Recovery", "Wiederaufbau"],
    card_advantage: ["Card advantage", "Kartenvorteil"],
    card_selection: ["Card selection", "Kartenauswahl"],
    board_control: ["Board control", "Feldkontrolle"],
    interaction: ["Interaction", "Interaktion"],
    counters: ["Loyalty and counters", "Loyalität und Marken"],
    finisher: ["Finisher", "Siegoption"],
  };
  const rolesText = values => (values || []).map(role => roles[role] ? copy(...roles[role]) : "").filter(Boolean).join(" · ");

  function ownershipText(value) {
    if (value === "owned") return copy("Owned", "Im Besitz");
    if (value === "not_owned") return copy("Not owned", "Nicht im Besitz");
    return copy("Ownership unknown", "Besitz unbekannt");
  }

  function inclusionText(row) {
    const source = row.source === "local_tam_decklists"
      ? copy("Local Tam lists", "Lokale Tam-Listen")
      : row.source === "imported_tam_evidence"
        ? copy("Imported TAM evidence", "Importierte TAM-Evidenz")
        : copy("Imported EDHREC view", "Importierte EDHREC-Ansicht");
    const fraction = row.status === "recorded" ? `${row.n}/${row.total}`
      : row.status === "lower_bound" ? copy(`At least ${row.n}/${row.total}`, `Mindestens ${row.n}/${row.total}`)
        : copy("Unknown", "Unbekannt");
    return [source, row.cohort, row.snapshot_date || copy("No source date", "Kein Quelldatum"),
      row.snapshot_ref, fraction].filter(Boolean).join(" · ");
  }

  function factText(fact, item) {
    if (fact === "chosen_color_on_entry") return copy(
      "Choose one colour as it enters. The ordinary mana ability uses that colour.",
      "Beim Ins-Spiel-Kommen eine Farbe wählen. Die normale Manafähigkeit nutzt diese Farbe.");
    if (fact === "paid_color_fixing") return copy(
      "The flexible colour option costs mana to activate.",
      "Für die flexible Farboption musst du zusätzlich Mana bezahlen.");
    if (fact === "restricted_colored_mana") return copy(
      "A separate ability makes coloured mana you can only spend as stated in the Oracle text.",
      "Eine eigene Fähigkeit erzeugt farbiges Mana, das nur wie im Oracle-Text angegeben genutzt werden darf.");
    if (fact === "fixing") return item.produced_colors.length > 1
      ? copy(`Mana colours recorded: ${item.produced_colors.join("")}`, `Erfasste Manafarben: ${item.produced_colors.join("")}`)
      : copy("Colour choice in Oracle text", "Farbwahl im Oracle-Text");
    if (fact === "tapped_text") return copy("Tapped entry in Oracle text", "Getapptes Ins-Spiel-Kommen im Oracle-Text");
    return copy("Opponent scope or other turns in Oracle text", "Gegnerumfang oder andere Züge im Oracle-Text");
  }

  function evidenceText(view) {
    if (!view.available) return copy("Evidence unavailable; default order.", "Evidenz nicht verfügbar; Standardreihenfolge.");
    const win = view.cohorts.find(row => row.selected && row.bracket === view.winning_bracket && row.source === view.winning_source);
    const parts = [];
    const label = row => `${row.source === "edhrec" ? "EDHREC" : "Archidekt"} B${row.bracket}`;
    if (win && win.n !== null) {
      parts.push(`${label(win)}: ${win.n}/${win.total} ${copy("decks", "Decks")}` +
        (win.snapshot_date ? ` (${win.snapshot_date})` : ""));
    } else {
      const selected = view.cohorts.filter(row => row.selected);
      const byReason = reason => selected.find(row => row.reason === reason);
      const conflict = byReason("conflict");
      const zero = byReason("recorded_zero");
      const unattested = byReason("unattested");
      const thin = byReason("thin_cohort");
      const singleton = byReason("singleton");
      if (conflict)
        parts.push(copy("Conflicting evidence rows; excluded from ordering.", "Widersprüchliche Evidenzzeilen; nicht für Sortierung verwendet."));
      else if (zero)
        parts.push(`${label(zero)}: 0/${zero.total} ${copy("decks (recorded zero)", "Decks (erfasste Null)")}`);
      else if (unattested)
        parts.push(`${label(unattested)}: ${copy("Unknown (unattested; excluded from ordering)", "Unbekannt (nicht attestiert; nicht für Sortierung verwendet)")}`);
      else if (thin)
        parts.push(`${label(thin)}: ${thin.n}/${thin.total} ${copy("decks (thin sample; excluded from ordering)", "Decks (dünne Datenbasis; nicht für Sortierung verwendet)")}`);
      else if (singleton)
        parts.push(`${label(singleton)}: ${singleton.n}/${singleton.total} ${copy("decks (recorded once; excluded from ordering)", "Decks (einmal erfasst; nicht für Sortierung verwendet)")}`);
      else
        parts.push(copy("No qualifying bracket evidence for this card.", "Keine qualifizierenden Bracket-Belege für diese Karte."));
    }
    if (view.guide_recommended) parts.push(copy("Guide: recommended", "Guide: Empfehlung"));
    if (view.guide_conflict) parts.push(copy("Context-dependent or conflicting advice; no ordering boost for that citation.", "Empfehlung kontextabhängig/widersprüchlich; kein Sortierbonus für diese Quelle."));
    return parts.join(" · ");
  }

  function evidenceSources(h, item, listedEvidence) {
    const view = item.evidence;
    if (!view || !Array.isArray(view.cohorts) || !Array.isArray(view.guides)) return null;
    const guideKinds = {
      recommended: ["Recommended", "Empfohlen"],
      conditional: ["Conditional", "Bedingt"],
      mention: ["Mentioned", "Erwähnt"],
      recommended_cut: ["Advised against", "Zum Streichen empfohlen"],
    };
    const cohortReasons = {
      alternative: ["Separate source", "Separate Quelle"],
      conflict_alternative: ["Source excluded after conflict", "Quelle wegen Konflikt ausgeschlossen"],
      conflict: ["Conflicting source records", "Widersprüchliche Quellenbelege"],
      unattested: ["Not attested", "Nicht attestiert"],
      thin_cohort: ["Thin sample", "Dünne Datenbasis"],
      singleton: ["Recorded once", "Einmal erfasst"],
      recorded_zero: ["Recorded zero", "Erfasste Null"],
    };
    const rows = view.cohorts.map(row => {
      const label = row.source === "edhrec" ? "EDHREC" : "Archidekt";
      const fraction = row.n === null
        ? row.total === null ? copy("Unknown", "Unbekannt") : copy(`Unknown / ${row.total}`, `Unbekannt / ${row.total}`)
        : `${row.n}/${row.total} ${copy("decks", "Decks")}`;
      const winner = row.selected && row.bracket === view.winning_bracket && row.source === view.winning_source;
      const used = winner && listedEvidence?.winning_bracket === row.bracket &&
        listedEvidence.winning_source === row.source && listedEvidence.cohorts.some(prior =>
          prior.selected && prior.bracket === row.bracket && prior.source === row.source &&
          prior.n === row.n && prior.total === row.total && prior.snapshot_ref === row.snapshot_ref);
      const eligibility = used ? copy("Used for ordering", "Für Sortierung verwendet") : winner
        ? copy("Ordering input if Evidence first is selected", "Sortiergrundlage bei Auswahl von Evidenz zuerst")
        : copy("Eligible, not used", "Zulässig, nicht verwendet");
      const reason = row.reason === "eligible" ? eligibility
        : Object.hasOwn(cohortReasons, row.reason) ? copy(...cohortReasons[row.reason]) : "";
      const classification = row.source === "edhrec"
        ? copy("Platform classification; category-capped", "Plattform-Klassifikation; begrenzte Kategorien")
        : copy("Author-reported bracket; captured sample", "Bracket laut Autor; erfasste Stichprobe");
      const coverage = row.nominal_rows == null ? "" : copy(
        "Nominal denominator from " + row.nominal_rows + " source rows",
        "Üblicher Nenner aus " + row.nominal_rows + " Quellenzeilen");
      return h("li", {}, [`${label} B${row.bracket}`, classification, fraction, reason, coverage, row.snapshot_date, row.snapshot_ref]
        .filter(Boolean).join(" · "));
    });
    const guides = view.guides.map(note => {
      const label = Object.hasOwn(guideKinds, note.kind) ? copy(...guideKinds[note.kind]) : copy("Guide", "Guide");
      const date = note.retrieved_at ? copy(`Captured ${note.retrieved_at}`, `Erfasst am ${note.retrieved_at}`) : "";
      const bracket = note.bracket_reported ? copy(`Source bracket ${note.bracket_reported}`, `Quell-Bracket ${note.bracket_reported}`) : "";
      return h("li", {}, h("a", {href: note.url, target: "_blank", rel: "noopener noreferrer"}, note.source),
        " · ", [label, bracket, note.role, note.condition, date, note.snapshot_ref].filter(Boolean).join(" · "));
    });
    if (!rows.length && !guides.length) return null;
    return h("section", {},
      h("h5", {}, copy("Evidence-order sources", "Quellen zur Evidenzsortierung")),
      rows.length ? h("p", {class: "muted"}, copy(
        "Each count uses its own source and denominator. Brackets describe deck lists, not card strength. These counts do not filter by strategy, card role or table size.",
        "Jede Angabe hat ihre eigene Quelle und ihren eigenen Nenner. Brackets beschreiben Decklisten, keine Kartenstärke. Die Zahlen sind nicht nach Strategie, Kartenrolle oder Tischgröße gefiltert.")) : null,
      bracketBreakdown(h, view),
      rows.length ? h("ul", {class: "tam-usage-list"}, ...rows) : null,
      guides.length ? h("ul", {class: "tam-usage-list"}, ...guides) : null,
      view.guide_recommended ? h("p", {class: "muted"}, listedEvidence?.guide_recommended
        ? copy("Guide credit applied once.", "Guide-Bonus einmal berücksichtigt.")
        : copy("Guide credit counts once in Evidence first.", "Bei Evidenz zuerst zählt der Guide-Bonus einmal.")) : null,
      view.guide_conflict ? h("p", {class: "muted"}, copy("No credit for conflicting citations.", "Kein Bonus bei widersprüchlichem Beleg.")) : null);
  }

  // Only the server's attested, selected EDHREC observations. Never infer a
  // rate from a nominal denominator, another source, or a guide mention.
  function bracketBreakdown(h, view) {
    if (view.available !== true || !view.cohorts.some(row => row.source === "edhrec")) return null;
    const unknown = copy("Unknown", "Unbekannt");
    const rows = [3, 4, 5].map(bracket => {
      const matches = view.cohorts.filter(row => row.source === "edhrec" && row.bracket === bracket);
      const row = matches.length === 1 ? matches[0] : null;
      let text = unknown;
      if (row?.selected === true && row.attested === true && row.status === "recorded" &&
          Number.isSafeInteger(row.total) && row.total > 0 &&
          Number.isSafeInteger(row.n) && row.n >= 0 && row.n <= row.total &&
          typeof row.snapshot_ref === "string" && /^[0-9a-f]{16}$/.test(row.snapshot_ref) &&
          typeof row.snapshot_date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(row.snapshot_date) &&
          Number.isFinite(Date.parse(row.snapshot_date)) &&
          new Date(row.snapshot_date).toISOString().slice(0, 10) === row.snapshot_date) {
        const {n, total, reason, snapshot_date} = row;
        if (total < 20 && reason === "thin_cohort") {
          text = copy("Thin sample", "Dünne Datenbasis") + ` · N=${total} · ${snapshot_date}`;
        } else if (total >= 20 && n === 1 && reason === "singleton") {
          text = copy("Recorded once", "Einmal erfasst") + ` · 1/${total} · ${snapshot_date}`;
        } else if (total >= 20 && n === 0 && reason === "recorded_zero") {
          text = copy("Recorded zero", "Erfasste Null") + ` · 0/${total} · ${snapshot_date}`;
        } else if (total >= 20 && n >= 2 && reason === "eligible") {
          const rate = StudioUI.withWorkspacePresentation(() => {
            const share = n / total;
            if (share < 0.0005) return "<" + StudioUI.pct(0.001, 1);
            if (share >= 0.9995 && n < total) return ">" + StudioUI.pct(0.999, 1);
            return StudioUI.pct(share, 1);
          });
          text = `${n}/${total} · ${rate} · ${snapshot_date}`;
        }
      }
      return h("li", {}, h("strong", {}, `B${bracket} `), text);
    });
    return h("details", {class: "tam-dc-sub"},
      h("summary", {}, copy("EDHREC · share of Tam decks by bracket", "EDHREC · Anteil an Tam-Decks je Bracket")),
      h("ul", {class: "tam-usage-list"}, ...rows),
      h("p", {class: "muted"}, copy(
        "Lists, not games. A missing entry does not mean zero. These data cannot show which cards appear together.",
        "Listen, keine Partien. Ein fehlender Eintrag bedeutet nicht null. Welche Karten gemeinsam vorkommen, zeigen diese Daten nicht.")));
  }

  function walkerFitNote(h, fit) {
    if (!fit) return null;
    const kinds = {
      positive: copy("Positive guide example", "Positive Guide-Empfehlung"),
      contextual: copy("Guide context", "Guide-Kontext"),
      conditional: copy("Conditional guide example", "Bedingte Guide-Empfehlung"),
      reuse: copy("Existing guide evidence", "Vorhandener Guide-Beleg"),
    };
    const localLink = (url, label) => h("a", {href: url, target: "_blank",
      rel: "noopener noreferrer", referrerpolicy: "no-referrer"}, label);
    return h("section", {class: "tam-guide-pick tam-walker-fit"},
      h("h5", {}, copy("Reviewed TAM fit", "Geprüfter TAM-Fit")),
      h("p", {}, h("strong", {}, fit.first_compare
        ? copy("Compare first", "Zuerst vergleichen") : copy("Role option", "Rollenoption")),
        " · ", copy(fit.benefit_en, fit.benefit_de)),
      h("p", {}, copy("Limit: ", "Grenze: "), copy(fit.limit_en, fit.limit_de)),
      h("p", {class: "muted"}, copy("Rules-based assessment, not measured large-table performance.",
        "Aus den Regeln abgeleitet, keine Messung für große Runden.")),
      h("p", {class: "muted"},
        localLink(fit.source_url, fit.source_title), " · ", kinds[fit.source_kind],
        " · ", localLink(fit.mechanics_url, copy("Card rules", "Kartenregeln")),
        " · ", copy("Reviewed ", "Geprüft am "), fit.reviewed_on));
  }

  function mount({h, api, scope, live, cardActions = () => null, selectionChanged = () => {}}) {
    const group = h("select", {"aria-label": copy("Card group", "Kartengruppe")},
      ...groups.map(([value, en, de]) => h("option", {value}, copy(en, de))));
    const facet = h("select", {"aria-label": copy("Evidence or role filter", "Beleg- oder Rollenfilter")},
      ...facets.map(([value, en, de]) => h("option", {value}, copy(en, de))),
      h("optgroup", {label: copy("Reviewed jobs for Tam", "Geprüfte Aufgaben für Tam")},
        ...Object.entries(jobs).map(([value, [en, de]]) => h("option", {value}, copy(en, de)))),
      h("optgroup", {label: copy("Card roles", "Kartenrollen")},
        ...Object.entries(roles).map(([value, [en, de]]) => h("option", {value}, copy(en, de)))));
    const owned = h("input", {type: "checkbox"});
    const guideSort = h("option", {value: "guide_first"}, copy("Guide recommendations first", "Guide-Empfehlungen zuerst"));
    const evidenceSort = h("option", {value: "evidence_first"}, copy("Evidence first", "Evidenz zuerst"));
    const sort = h("select", {"aria-label": copy("Result order", "Treffersortierung")},
      h("option", {value: "name_asc"}, copy("Name (A–Z)", "Name (A–Z)")),
      h("option", {value: "name_desc"}, copy("Name (Z–A)", "Name (Z–A)")),
      guideSort, evidenceSort);
    const evidenceNote = h("p", {class: "muted", hidden: true}, copy(
      "Orders by documented deck usage and explicit guide recommendations. Not a measure of card strength, win probability, or suitability for 6–8 players.",
      "Ordnet nach dokumentierter Deckverwendung und expliziten Guide-Empfehlungen. Keine Aussage über Kartenstärke, Siegchance oder Eignung für 6–8 Spieler."));
    const orderNote = h("p", {class: "muted", hidden: true}, copy(
      "Explicit guide recommendations first, then by name. Verified deck cohorts for Brackets 3, 4 and 5 are not available for this order.",
      "Zuerst ausdrückliche Guide-Empfehlungen, danach nach Name. Für diese Sortierung sind keine geprüften Deckdaten für Bracket 3, 4 oder 5 hinterlegt."));
    const phrase = h("input", {type: "search", maxLength: 120,
      id: "tam-discovery-query",
      placeholder: copy("Card name or Oracle words", "Kartenname oder Oracle-Text")});
    const status = h("p", {class: "tam-result-status", role: "status", "aria-live": "polite"});
    const tips = h("details", {class: "tam-evidence", hidden: true});
    const selected = h("section", {class: "tam-selection", "aria-label": copy("Selected card", "Gewählte Karte")});
    const results = h("ul", {class: "tam-result-list", "aria-label": copy("Discovery results", "Gefundene Karten")});
    const resultsPane = h("div", {class: "tam-results-pane"}, results);
    const fitShortlist = h("details", {class: "tam-evidence tam-fit-shortlist", hidden: true});
    const shortlistSlot = h("div", {class: "tam-shortlist-slot"});
    const inspector = h("div", {class: "tam-inspector"}, shortlistSlot, selected);
    const prev = h("button", {type: "button", class: "small", disabled: true}, copy("Previous", "Zurück"));
    const next = h("button", {type: "button", class: "small", disabled: true}, copy("Next", "Weiter"));
    const clear = h("button", {type: "button", class: "small", hidden: true,
      onclick: () => { facet.value = "all"; phrase.value = ""; owned.checked = false; apply(); phrase.focus(); }},
      copy("Clear filters", "Filter zurücksetzen"));
    const broaden = h("button", {type: "button", class: "small", hidden: true,
      onclick: () => {
        if (!shownScope || !sameScope(shownScope) || !live()) { recheck(); return; }
        group.value = "catalog";
        owned.checked = false;
        apply();
        phrase.focus();
      }}, copy("Search all card names, including unowned", "Alle Kartennamen durchsuchen, auch ohne Besitz"));
    const walkerCatalog = h("p", {id: "tam-walker-catalog-note", class: "muted"}, copy(
      "Local Commander-legal catalog, including cards without guide evidence. This shortcut clears the search but keeps your ownership filter.",
      "Lokaler Commander-legaler Katalog. Karten ohne Guide sind dabei. Diese Auswahl leert die Suche, der Besitzfilter bleibt unverändert."));
    const catalogNote = h("p", {id: "tam-all-catalog-note", class: "muted", hidden: true}, copy(
      "Browse the imported Commander catalog. Search by card or face name. Older imports may lack paper availability.",
      "Durchsuche den importierten Commander-Katalog nach Karten- oder Seitennamen. Bei älteren Importen kann die Papierverfügbarkeit fehlen."));
    const presets = [
      {group: "planeswalkers", facet: "all", primary: true, label: ["All Planeswalkers", "Alle Planeswalker"]},
      {group: "planeswalkers", facet: "guide", label: ["Guide walker picks", "Planeswalker aus Guides"]},
      {group: "lands", facet: "fixing", label: ["Mana lands", "Farbländer"]},
      {group: "support", facet: "multiplayer", label: ["Table support", "Unterstützung für große Tische"]},
      {group: "catalog", facet: "all", label: ["All Legal Cards", "Alle legalen Karten"]},
    ];
    const quickButtons = presets.map(preset => h("button", {
      type: "button", class: preset.primary ? "small primary" : "small", "aria-pressed": "false",
      ...(preset.primary ? {"aria-describedby": "tam-walker-catalog-note"} : {}),
      onclick: () => {
        group.value = preset.group;
        facet.value = preset.facet;
        phrase.value = "";
        apply();
        if (preset.group === "catalog") phrase.focus();
      },
    }, copy(...preset.label)));
    const ownedQuick = h("button", {type: "button", class: "small", "aria-pressed": "false",
      onclick: () => { owned.checked = !owned.checked; apply(); }}, copy("My collection", "Meine Sammlung"));
    const quick = h("div", {class: "tam-quick", role: "group", "aria-label": copy("Quick filters", "Schnellfilter")},
      ...quickButtons, ownedQuick);
    const form = h("form", {class: "tam-search"},
      h("div", {class: "tam-search-main"},
        h("label", {}, h("span", {class: "tam-field-label"}, copy("Search", "Suche")), phrase),
        h("button", {type: "submit", class: "small primary"}, copy("Find cards", "Karten finden"))),
      h("div", {class: "tam-fields"},
        h("label", {}, h("span", {class: "tam-field-label"}, copy("Card group", "Kartengruppe")), group),
        h("label", {}, h("span", {class: "tam-field-label"}, copy("Evidence or role", "Beleg oder Rolle")), facet),
        h("label", {}, h("span", {class: "tam-field-label"}, copy("Sort", "Sortierung")), sort),
        h("label", {class: "tam-owned"}, owned, copy("Owned only", "Nur im Besitz"))));
    const panel = h("section", {class: "tam-discovery"},
      form, quick, walkerCatalog, catalogNote,
      h("div", {class: "tam-picker"},
        h("section", {class: "tam-results", "aria-label": copy("Find a card", "Karte finden")},
          h("div", {class: "tam-results-toolbar"},
            h("h3", {}, copy("Cards", "Karten")),
            h("div", {class: "tam-pager", role: "group", "aria-label": copy("Result pages", "Ergebnisseiten")}, prev, next)),
          status, orderNote, evidenceNote, fitShortlist, resultsPane, broaden, clear),
        inspector),
      h("div", {class: "tam-picker-footer"}, tips, h("p", {class: "muted"}, copy(
        "Opponent wording is not measured 6–8-player performance.",
        "Gegnerformulierungen sind kein Leistungsnachweis für 6–8 Spieler."))));
    let serial = 0;
    let selection = 0;
    let page = 0;
    let nextOffset = null;
    let requested = {};
    let shownScope = null;
    let activeRow = null;
    function retireFitShortlist() {
      if (live() && panel.isConnected && fitShortlist.contains(document.activeElement)) phrase.focus();
      fitShortlist.hidden = true;
      fitShortlist.replaceChildren();
    }
    function emptySelection() {
      activeRow?.removeAttribute("aria-current");
      activeRow = null;
      selected.replaceChildren(h("h3", {}, copy("Inspect a card", "Karte ansehen")),
        h("p", {class: "muted"}, copy(
          "Choose a result to see its Oracle text and evidence. Shortlist markers do not add a card to your draft.",
          "Wähle einen Treffer für Oracle-Text und Belege. Markierungen fügen dem Entwurf keine Karte hinzu.")));
    }
    const pageSize = 20;
    // Scope is the same stamped, server-authorized variant context the Finder already uses.
    const snapshot = () => {
      const value = scope();
      return value && value.deck_id && value.branch && value.revision_id ? {
        deck_id: value.deck_id, branch: value.branch, revision_id: value.revision_id,
        draft_stamp: value.draft_stamp || "", epoch: value.epoch,
      } : null;
    };
    const sameScope = before => JSON.stringify(before) === JSON.stringify(snapshot());
    const current = (before, request) => live() && panel.isConnected && request === serial && sameScope(before);
    const unavailable = () => copy(
      "Open a saved Tam variant first.", "Öffne zuerst eine gespeicherte Tam-Variante.");
    function recheck() {
      if (!shownScope || sameScope(shownScope)) return;
      const focused = document.activeElement;
      const refocus = live() && (selected.contains(focused) || results.contains(focused) ||
        fitShortlist.contains(focused) || focused === broaden || focused === prev || focused === next);
      shownScope = null;
      ++serial;
      ++selection;
      nextOffset = null;
      prev.disabled = next.disabled = true;
      emptySelection();
      retireFitShortlist();
      results.replaceChildren();
      broaden.hidden = clear.hidden = orderNote.hidden = evidenceNote.hidden = true;
      // Retire stale action anchors before the shortlist restores focus.
      selectionChanged();
      status.textContent = copy("The variant changed. Reopen the card picker.",
        "Die Variante wurde gewechselt. Öffne die Kartenauswahl erneut.");
      if (refocus) phrase.focus();
    }
    const url = ({epoch, ...before}, options) => "/api/tam/discovery?" +
      new URLSearchParams({...before, ...options}).toString();

    function sourceLink(note) {
      return h("a", {href: note.source_url, target: "_blank", rel: "noopener noreferrer",
        title: copy("Publication date when known; otherwise, the date the source was checked.",
          "Veröffentlichungsdatum, falls bekannt; sonst Datum der Quellenprüfung.")},
        `${note.source_title} · ${copy("Source date", "Quelldatum")}: ${note.source_date}`);
    }

    function showDetail(item, selectedIsCurrent, trigger, restoreFocus, listedEvidence) {
      const title = h("h4", {class: "tam-card-title", tabindex: "-1"}, item.name);
      const note = item.guide_notes.find(entry => entry.recommendation);
      const jobNote = item.guide_notes.find(entry => jobLabels(entry.jobs).length);
      const fitNote = walkerFitNote(h, item.walker_fit);
      const actions = cardActions(item, selectedIsCurrent);
      const back = h("button", {type: "button", class: "small",
        onclick: () => { if (selectedIsCurrent() && trigger.isConnected) trigger.focus(); }},
        copy("Back to results", "Zurück zu den Treffern"));
      const trace = h("details", {class: "tam-evidence"},
        h("summary", {}, copy("Sources & separate usage snapshots", "Quellen und getrennte Inklusionsbelege")),
        h("p", {class: "muted"}, copy(
          `Local Oracle catalog · ${item.catalog_date || "source date unknown"}`,
          `Lokaler Oracle-Katalog · ${item.catalog_date || "Quelldatum unbekannt"}`)),
        item.paper === "unknown" ? h("p", {class: "muted"},
          copy("Paper availability unknown", "Papierverfügbarkeit unbekannt")) : "");
      if (item.facts.length) trace.append(h("ul", {},
        ...item.facts.map(fact => h("li", {}, factText(fact, item)))));
      for (const entry of item.guide_notes) {
        const labels = rolesText(entry.roles);
        trace.append(h("p", {}, labels ? h("strong", {}, labels + ": ") : "",
          copy(entry.note_en, entry.note_de),
          " · ", copy(entry.scope_en, entry.scope_de), " · ", sourceLink(entry),
          entry.mechanics_url ? " · " : "",
          entry.mechanics_url ? h("a", {href: entry.mechanics_url, target: "_blank",
            rel: "noopener noreferrer"}, entry.mechanics_title) : null));
        if (entry.transfer_en && entry.transfer_de) trace.append(h("p", {class: "muted"},
          copy("Large-table idea, not a measured result: ", "Idee für große Tische, kein Messergebnis: "),
          copy(entry.transfer_en, entry.transfer_de)));
      }
      const sources = evidenceSources(h, item, listedEvidence);
      if (item.inclusion.length) trace.append(h("ul", {class: "tam-usage-list"},
        ...item.inclusion.map(row => h("li", {}, inclusionText(row)))));
      else if (!sources) trace.append(h("p", {}, copy(
        "No matching usage evidence recorded.", "Keine passenden Inklusionsbelege erfasst.")));
      if (sources) trace.append(sources);
      if (item.limited) trace.append(h("p", {class: "muted"}, copy("Partial coverage.", "Teilweise Abdeckung.")));
      const jobBlock = jobNote ? h("section", {class: "tam-guide-pick"},
        h("strong", {}, jobLabels(jobNote.jobs).join(" · ")),
        h("p", {}, copy(jobNote.note_en, jobNote.note_de)),
        h("a", {href: jobNote.mechanics_url, target: "_blank", rel: "noopener noreferrer"}, jobNote.mechanics_title))
        : fitNote ? null : h("p", {class: "tam-card-type muted"}, copy(
          "Specific Tam job not reviewed.", "Spezifische Tam-Aufgabe noch nicht geprüft."));
      selected.replaceChildren(
        h("div", {class: "tam-selection-title"},
          title, h("span", {class: "tam-stock", "data-stock": item.ownership}, ownershipText(item.ownership))),
        h("p", {class: "tam-card-type muted"}, [item.type_line, item.mana_cost].filter(Boolean).join(" · ")),
        ...(jobBlock ? [jobBlock] : []),
        h("p", {class: "tam-oracle pre-line"}, item.oracle_text === ""
          ? copy("No Oracle rules text.", "Kein Oracle-Regeltext.") : item.oracle_text),
        ...(fitNote ? [fitNote] : []),
        ...(note ? [h("div", {class: "tam-guide-pick"},
          h("strong", {}, copy("Guide pick", "Guide-Empfehlung")),
          h("p", {}, rolesText(note.recommendation.roles), " · ", copy(note.recommendation.why_en, note.recommendation.why_de)),
          sourceLink(note),
          h("p", {class: "muted"}, copy("No verified 6–8-seat results.", "Keine belegten Partien mit 6–8 Sitzen.")))] : []),
        h("div", {class: "tam-selection-actions"}, actions, back),
        trace);
      if (restoreFocus) title.focus();
    }

    async function loadDetail(id, trigger, listedEvidence) {
      const before = snapshot();
      if (!before || !live() || !shownScope || !sameScope(shownScope)) return recheck();
      const request = serial;
      const itemRequest = ++selection;
      activeRow?.removeAttribute("aria-current");
      activeRow = trigger;
      trigger.setAttribute("aria-current", "true");
      selected.replaceChildren(h("p", {role: "status"}, copy("Loading card…", "Karte wird geladen …")));
      selectionChanged();
      try {
        const item = await api(url(before, {oracle_id: id}));
        const selectedIsCurrent = () => current(before, request) && selection === itemRequest;
        if (!selectedIsCurrent()) return;
        if (item?.oracle_id !== id) throw new Error();
        showDetail(item, selectedIsCurrent, trigger, document.activeElement === trigger, listedEvidence);
      } catch (error) {
        if (current(before, request) && selection === itemRequest) {
          selected.replaceChildren(h("p", {role: "status"}, error?.status === 503 ? busy() :
            copy("Card unavailable for this variant.", "Karte für diese Variante nicht verfügbar.")));
        }
      }
    }

    function showFitShortlist(rows, before, request) {
      if (!Array.isArray(rows) || !rows.length) return;
      fitShortlist.open = false;
      fitShortlist.hidden = false;
      fitShortlist.append(h("summary", {}, copy("Reviewed TAM fit: compare first", "Geprüfter TAM-Fit: zuerst vergleichen")),
        h("div", {class: "tam-quick"}, ...rows.slice(0, 6).map(card =>
          h("button", {type: "button", class: "small", onclick: event => {
            if (current(before, request)) loadDetail(card.oracle_id, event.currentTarget, null);
          }}, card.name))));
    }

    function showTips(rows) {
      tips.replaceChildren();
      tips.hidden = !Array.isArray(rows) || rows.length === 0;
      if (tips.hidden) return;
      tips.append(h("summary", {}, copy("Guide tips for large tables", "Guide-Tipps für große Runden")),
        h("p", {class: "note"}, copy(
          "Ideas to test at your table, not measured 6–8-player performance.",
          "Ideen zum Ausprobieren, keine gemessene Leistung mit 6–8 Spielern.")),
        ...rows.map(tip => h("section", {},
          h("h4", {}, copy(tip.title_en, tip.title_de)),
          h("p", {}, copy(tip.advice_en, tip.advice_de)),
          h("ul", {}, ...tip.sources.map(source => h("li", {},
            h("a", {href: source.url, target: "_blank", rel: "noopener noreferrer"}, source.title)))))));
    }

    async function load(offset) {
      const before = snapshot();
      const request = ++serial;
      ++selection;
      shownScope = before;
      nextOffset = null;
      if ([prev, next, broaden].includes(document.activeElement)) phrase.focus();
      prev.disabled = next.disabled = true;
      emptySelection();
      retireFitShortlist();
      results.replaceChildren();
      resultsPane.scrollTop = 0;
      broaden.hidden = clear.hidden = orderNote.hidden = evidenceNote.hidden = true;
      selectionChanged();
      if (!before || !live()) {
        status.textContent = unavailable();
        return;
      }
      if (requested.group === "catalog") showTips([]);
      status.textContent = copy("Searching the local catalog…", "Lokaler Katalog wird durchsucht …");
      try {
        const answer = await api(url(before, {...requested, offset}));
        if (!current(before, request)) return;
        page = offset;
        nextOffset = answer.next_offset;
        orderNote.hidden = requested.sort !== "guide_first" || answer.evidence_order !== "attributed_guide_only";
        evidenceNote.hidden = requested.sort !== "evidence_first";
        if (requested.sort === "evidence_first") {
          evidenceNote.textContent = answer.evidence_order === "evidence_unavailable"
            ? copy("Evidence unavailable; default order.", "Evidenz nicht verfügbar; Standardreihenfolge.")
            : copy(
              "Orders by documented deck usage and explicit guide recommendations. Not a measure of card strength, win probability, or suitability for 6–8 players.",
              "Ordnet nach dokumentierter Deckverwendung und expliziten Guide-Empfehlungen. Keine Aussage über Kartenstärke, Siegchance oder Eignung für 6–8 Spieler.");
          if (answer.limited)
            evidenceNote.textContent += " " + copy(
              "Scan limit reached; ordering covers only the checked subset.",
              "Scan-Grenze erreicht; die Sortierung umfasst nur die geprüfte Teilmenge.");
        }
        if (offset === 0) showTips(answer.tips);
        showFitShortlist(answer.fit_shortlist, before, request);
        if (answer.rows.length) {
          status.textContent = copy(`${answer.rows.length} cards on this page.`, `${answer.rows.length} Karten auf dieser Seite.`);
          results.replaceChildren(...answer.rows.map(item => {
            const note = item.guide_notes?.find(value => value.recommendation);
            const listedEvidence = answer.evidence_order === "evidence_first" ? item.evidence : null;
            return h("li", {class: "tam-result"},
              h("div", {class: "tam-result-head"},
                h("button", {type: "button", class: "tam-result-card",
                  onclick: event => loadDetail(item.oracle_id, event.currentTarget, listedEvidence)}, item.name),
                h("span", {class: "tam-stock", "data-stock": item.ownership}, ownershipText(item.ownership))),
              note ? h("p", {class: "tam-result-meta"}, copy("Guide pick: ", "Guide-Empfehlung: "),
                rolesText(note.recommendation.roles), " · ",
                h("a", {href: note.source_url, target: "_blank", rel: "noopener noreferrer"}, note.source_title)) :
                h("p", {class: "tam-result-meta muted"}, item.type_line),
              requested.group === "catalog" && item.paper === "unknown" ? h("p", {class: "tam-result-meta muted"},
                copy("Paper availability unknown", "Papierverfügbarkeit unbekannt")) : "",
              item.sample ? h("p", {class: "tam-result-meta muted"}, inclusionText(item.sample)) : "",
              item.evidence ? h("p", {class: "tam-result-meta muted"}, evidenceText(item.evidence)) : "");
          }));
        } else {
          const filtered = requested.group !== "catalog" || requested.owned;
          status.textContent = filtered
            ? copy("No matches with the current filters.", "Keine Treffer mit den aktuellen Filtern.")
            : copy("No matches in the checked portion of the imported catalog.", "Keine Treffer im geprüften Teil des importierten Katalogs.");
          broaden.hidden = !filtered;
          clear.hidden = facet.value === "all" && !phrase.value.trim() && !owned.checked;
        }
        if (answer.limited) status.textContent += " " + copy("Coverage is limited.", "Die Abdeckung ist begrenzt.");
        prev.disabled = offset === 0;
        next.disabled = nextOffset === null;
      } catch (error) {
        if (current(before, request)) {
          status.textContent = error?.status === 503 ? busy() :
            copy("Discovery is unavailable for this variant.", "Kartensuche für diese Variante nicht verfügbar.");
        }
      }
    }

    function apply() {
      const catalog = group.value === "catalog";
      catalogNote.hidden = !catalog;
      facet.disabled = guideSort.disabled = evidenceSort.disabled = catalog;
      phrase.placeholder = catalog ? copy("Card name", "Kartenname")
        : copy("Card name or Oracle words", "Kartenname oder Oracle-Text");
      if (catalog) {
        facet.value = "all";
        if (!["name_asc", "name_desc"].includes(sort.value)) sort.value = "name_asc";
      }
      requested = {group: group.value, facet: facet.value, owned: owned.checked, query: phrase.value.trim(), sort: sort.value};
      quickButtons.forEach((button, index) => {
        const preset = presets[index];
        button.setAttribute("aria-pressed", String(group.value === preset.group &&
          facet.value === preset.facet && (catalog || !requested.query)));
      });
      ownedQuick.setAttribute("aria-pressed", String(owned.checked));
      load(0);
    }
    form.addEventListener("submit", event => { event.preventDefault(); apply(); });
    group.addEventListener("change", apply);
    facet.addEventListener("change", apply);
    owned.addEventListener("change", apply);
    sort.addEventListener("change", apply);
    prev.addEventListener("click", () => load(Math.max(0, page - pageSize)));
    next.addEventListener("click", () => { if (nextOffset !== null) load(nextOffset); });
    return {panel, shortlistSlot, recheck, refresh: () => load(page), open({focus = true} = {}) { if (focus) phrase.focus(); apply(); }};
  }

  return {mount, jobLabels, evidenceSources};
})();
