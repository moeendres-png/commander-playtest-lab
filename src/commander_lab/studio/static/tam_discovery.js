"use strict";
// Optional native panel. The existing Tam dialog supplies scope, lifecycle and actions.
const StudioTamDiscovery = (() => {
  const copy = (en, de) => typeof StudioLocale === "undefined" ? en : StudioLocale.text(en, de);
  const groups = [
    ["planeswalkers", "Planeswalkers", "Planeswalker"],
    ["lands", "Lands", "Länder"],
    ["support", "Support", "Unterstützung"],
  ];
  const facets = [
    ["all", "All", "Alle"],
    ["guide", "Guide picks", "Guide-Empfehlungen"],
    ["studied", "Observed usage", "Beobachtete Inklusion"],
    ["multiplayer", "Multiplayer wording", "Mehrspieler im Regeltext"],
  ];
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

  function mount({h, api, scope, live, cardActions = () => null, selectionChanged = () => {}}) {
    const group = h("select", {"aria-label": copy("Card group", "Kartengruppe")},
      ...groups.map(([value, en, de]) => h("option", {value}, copy(en, de))));
    const facet = h("select", {"aria-label": copy("Evidence or role filter", "Beleg- oder Rollenfilter")},
      ...facets.map(([value, en, de]) => h("option", {value}, copy(en, de))),
      h("optgroup", {label: copy("Card roles", "Kartenrollen")},
        ...Object.entries(roles).map(([value, [en, de]]) => h("option", {value}, copy(en, de)))));
    const owned = h("input", {type: "checkbox"});
    const sort = h("select", {"aria-label": copy("Name order", "Namenssortierung")},
      h("option", {value: "name_asc"}, copy("Name (A–Z)", "Name (A–Z)")),
      h("option", {value: "name_desc"}, copy("Name (Z–A)", "Name (Z–A)")));
    const phrase = h("input", {type: "search", maxLength: 120,
      placeholder: copy("Card name or Oracle words", "Kartenname oder Oracle-Text")});
    const status = h("p", {role: "status", "aria-live": "polite"});
    const tips = h("details", {hidden: true});
    const selected = h("section", {"aria-label": copy("Selected card", "Gewählte Karte")});
    const results = h("ul", {"aria-label": copy("Discovery results", "Gefundene Karten")});
    const prev = h("button", {type: "button", class: "small", disabled: true}, copy("Previous", "Zurück"));
    const next = h("button", {type: "button", class: "small", disabled: true}, copy("Next", "Weiter"));
    const form = h("form", {},
      h("div", {class: "actions"}, group, facet, sort,
        h("label", {}, owned, copy("Owned only", "Nur im Besitz"))),
      h("div", {class: "actions"}, h("label", {}, copy("Search", "Suche"), phrase),
        h("button", {type: "submit", class: "small"}, copy("Find cards", "Karten finden"))));
    const panel = h("section", {},
      h("h3", {}, copy("Discover cards for Tam", "Karten für Tam entdecken")),
      form, status,
      h("p", {class: "muted"}, copy(
        "Printed effects and local snapshots. Opponent wording is not measured 6–8-player performance.",
        "Gedruckte Effekte und lokale Snapshots. Gegnerformulierungen sind kein Leistungsnachweis für 6–8 Spieler.")),
      tips, selected, results, h("div", {class: "actions"}, prev, next));
    let serial = 0;
    let selection = 0;
    let page = 0;
    let nextOffset = null;
    let requested = {};
    let shownScope = null;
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
        focused === prev || focused === next);
      shownScope = null;
      ++serial;
      ++selection;
      nextOffset = null;
      prev.disabled = next.disabled = true;
      selected.replaceChildren();
      results.replaceChildren();
      // Retire stale action anchors before the shortlist restores focus.
      selectionChanged();
      status.textContent = unavailable();
      if (refocus) phrase.focus();
    }
    const url = ({epoch, ...before}, options) => "/api/tam/discovery?" +
      new URLSearchParams({...before, ...options}).toString();

    function showDetail(item, selectedIsCurrent, restoreFocus) {
      const title = h("h4", {tabindex: "-1"}, item.name);
      const texts = [title, h("p", {},
        [item.type_line, item.mana_cost, ownershipText(item.ownership)].filter(Boolean).join(" · ")),
      h("p", {class: "pre-line"}, item.oracle_text),
      h("p", {class: "muted"}, copy(
        `Local Oracle catalog · ${item.catalog_date || "source date unknown"}`,
        `Lokaler Oracle-Katalog · ${item.catalog_date || "Quelldatum unbekannt"}`))];
      if (item.facts.length) {
        texts.push(h("ul", {}, ...item.facts.map(fact => h("li", {}, factText(fact, item)))));
      }
      for (const note of item.guide_notes) {
        const labels = rolesText(note.roles);
        const pick = note.recommendation;
        if (pick) texts.push(h("p", {}, h("strong", {},
          copy("Guide recommendation: ", "Guide-Empfehlung: ")),
          rolesText(pick.roles) + " · ", copy(pick.why_en, pick.why_de)));
        texts.push(h("p", {}, labels ? h("strong", {}, labels + ": ") : "",
          copy(note.note_en, note.note_de),
          " · ", copy(note.scope_en, note.scope_de), " · ",
          h("a", {href: note.source_url, target: "_blank", rel: "noopener noreferrer"},
            `${note.source_title} (${note.source_date})`),
          note.mechanics_url ? " · " : "",
          note.mechanics_url ? h("a", {href: note.mechanics_url, target: "_blank",
            rel: "noopener noreferrer"}, note.mechanics_title) : null));
        if (note.transfer_en && note.transfer_de) texts.push(h("p", {class: "muted"},
          copy("For larger pods · not playtested: ", "Für große Tische · nicht getestet: "),
          copy(note.transfer_en, note.transfer_de)));
      }
      texts.push(h("h5", {}, copy("Separate usage snapshots", "Getrennte Inklusionsbelege")));
      if (item.inclusion.length) {
        texts.push(h("ul", {}, ...item.inclusion.map(row => h("li", {}, inclusionText(row)))));
      } else {
        texts.push(h("p", {}, copy("No matching usage evidence recorded.", "Keine passenden Inklusionsbelege erfasst.")));
      }
      if (item.limited) texts.push(h("p", {}, copy("Partial coverage.", "Teilweise Abdeckung.")));
      const actions = cardActions(item, selectedIsCurrent);
      if (actions) texts.splice(1, 0, actions);
      selected.replaceChildren(...texts);
      if (restoreFocus) title.focus();
    }

    async function loadDetail(id, trigger) {
      const before = snapshot();
      if (!before || !live() || !shownScope || !sameScope(shownScope)) return recheck();
      const request = serial;
      const itemRequest = ++selection;
      selected.replaceChildren(h("p", {role: "status"}, copy("Loading card…", "Karte wird geladen …")));
      selectionChanged();
      try {
        const item = await api(url(before, {oracle_id: id}));
        const selectedIsCurrent = () => current(before, request) && selection === itemRequest;
        if (selectedIsCurrent() && item.oracle_id === id)
          showDetail(item, selectedIsCurrent, document.activeElement === trigger);
      } catch {
        if (current(before, request) && selection === itemRequest) {
          selected.replaceChildren(h("p", {role: "status"},
            copy("Card unavailable for this variant.", "Karte für diese Variante nicht verfügbar.")));
        }
      }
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
      if (document.activeElement === prev || document.activeElement === next) phrase.focus();
      prev.disabled = next.disabled = true;
      selected.replaceChildren();
      results.replaceChildren();
      selectionChanged();
      if (!before || !live()) {
        status.textContent = unavailable();
        return;
      }
      status.textContent = copy("Searching the local catalog…", "Lokaler Katalog wird durchsucht …");
      try {
        const answer = await api(url(before, {...requested, offset}));
        if (!current(before, request)) return;
        page = offset;
        nextOffset = answer.next_offset;
        if (offset === 0) showTips(answer.tips);
        if (answer.rows.length) {
          status.textContent = copy(`${answer.rows.length} cards on this page.`, `${answer.rows.length} Karten auf dieser Seite.`);
          results.replaceChildren(...answer.rows.map(item => {
            const note = item.guide_notes?.find(value => value.recommendation);
            return h("li", {},
              h("button", {type: "button", class: "small", onclick: event => loadDetail(item.oracle_id, event.currentTarget)}, item.name),
              h("span", {class: "muted"}, ` · ${ownershipText(item.ownership)}`),
              note ? h("p", {class: "muted"}, copy("Guide pick: ", "Guide-Empfehlung: "),
                rolesText(note.recommendation.roles), " · ",
                h("a", {href: note.source_url, target: "_blank", rel: "noopener noreferrer"}, note.source_title)) : "",
              item.sample ? h("p", {class: "muted"}, inclusionText(item.sample)) : "");
          }));
        } else {
          status.textContent = copy("No matches in the checked catalog.", "Keine Treffer im geprüften Katalog.");
        }
        if (answer.limited) status.textContent += " " + copy("Coverage is limited.", "Die Abdeckung ist begrenzt.");
        prev.disabled = offset === 0;
        next.disabled = nextOffset === null;
      } catch {
        if (current(before, request)) {
          status.textContent = copy("Discovery is unavailable for this variant.", "Kartensuche für diese Variante nicht verfügbar.");
        }
      }
    }

    function apply() {
      requested = {group: group.value, facet: facet.value, owned: owned.checked, query: phrase.value.trim(), sort: sort.value};
      load(0);
    }
    form.addEventListener("submit", event => { event.preventDefault(); apply(); });
    group.addEventListener("change", apply);
    facet.addEventListener("change", apply);
    owned.addEventListener("change", apply);
    sort.addEventListener("change", apply);
    prev.addEventListener("click", () => load(Math.max(0, page - pageSize)));
    next.addEventListener("click", () => { if (nextOffset !== null) load(nextOffset); });
    return {panel, recheck, refresh: () => load(page), open({focus = true} = {}) { if (focus) phrase.focus(); apply(); }};
  }

  return {mount};
})();
