// TAM deck check: one read-only summary of the verified Studio draft/revision.
const StudioTamDraftRoles = (() => {
  const keys = ["deck_id", "branch", "revision_id", "draft_stamp"];
  const groups = [
    ["Deck foundation", "Deckgrundlage", [
      ["land", "Lands", "Länder"],
      ["planeswalker", "Planeswalkers", "Planeswalker"],
      ["tam_color_source", "Color for Tam’s activation", "Farbe für Tams Aktivierung"],
      ["color_fixing", "Multiple color options", "Mehrfarbige Manaquellen"],
      ["walker_restricted_mana", "Walker spell–only mana", "Mana nur für Walker-Zauber"],
    ]],
    ["Support roles", "Unterstützende Rollen", [
      ["ramp", "Ramp", "Ramp"], ["card_draw", "Card draw", "Kartenziehen"],
      ["card_selection", "Card selection", "Kartenauswahl"],
      ["value_engine", "Repeatable value", "Wiederholbarer Vorteil"],
      ["attack_protection", "Protection from attacks", "Angriffsschutz"],
      ["removal_response", "Response to removal", "Antwort auf Removal"],
      ["recovery", "Recovery", "Wiederaufbau"],
      ["spot_interaction", "Single-target interaction", "Interaktion gegen Einzelziele"],
      ["stack_interaction", "Stack interaction", "Interaktion auf dem Stapel"],
      ["board_control", "Board control", "Boardkontrolle"],
      ["loyalty_support", "Loyalty support", "Loyalitäts-Synergien"],
      ["finite_finisher", "Finite win paths", "Endliche Siegwege"],
    ]],
  ];

  // Authored reference, not a counted cohort or input to the draft assessment.
  // Preserve the publisher's overlapping groups rather than mapping them onto the role rows.
  const authoredReference = {
    version: "shielded-lotus-tam-shape-v1",
    source: "Shielded Lotus",
    section: "Wie viele Planeswalker brauchen wir?",
    url: "https://shielded-lotus.com/blogs/news/tam-the-possibility-commander-guide-deep-dive",
    checkedOn: "2026-12-12",
    rows: [
      ["Lands", "Länder", 36, 38],
      ["Ramp & color fixing", "Ramp und Farbfixing", 12, 14],
      ["Planeswalkers", "Planeswalker", 18, 25],
      ["Card draw / card advantage", "Kartenziehen und Kartenvorteil", 8, 10],
      ["Removal & interaction", "Removal und Interaktion", 8, 10],
      ["Board wipes", "Boardwipes", 3, 5],
      ["Protection", "Schutz", 5, 8],
      ["Proliferate & counter synergy", "Wuchern und Marken-Synergien", 6, 10],
      ["Finishers / special engines", "Siegwege und besondere Engines", 3, 5],
    ],
  };

  const counts = ["direct", "conditional", "assessed_absent", "unassessed"];
  const roleKeys = new Set(groups.flatMap(([, , roles]) => roles.map(([key]) => key)));
  const count = value => Number.isSafeInteger(value) && value >= 0;
  const types = value => Array.isArray(value) && value.every(member => typeof member === "string");

  function capture(value) {
    if (!value || !keys.every(key => typeof value[key] === "string") ||
        !Number.isSafeInteger(value.epoch) || value.epoch < 0 ||
        !keys.slice(0, -1).every(key => value[key].length > 0)) return null;
    const target = Object.fromEntries(keys.map(key => [key, value[key]]));
    return {target, key: JSON.stringify([...keys.map(key => target[key]), value.epoch])};
  }

  function verified(answer, target) {
    if (!answer?.scope || !keys.every(key => answer.scope[key] === target[key]) ||
        answer.basis !== (target.draft_stamp ? "working_draft" : "saved_revision") ||
        !count(answer.main_copies) || !count(answer.role_overlap_copies) ||
        answer.role_overlap_copies > answer.main_copies ||
        !types(answer.walker_subtypes?.fixed) || !types(answer.walker_subtypes?.face_dependent) ||
        !Array.isArray(answer.roles) || answer.roles.length !== roleKeys.size) return false;
    const unique = new Set(answer.roles.map(row => row?.role));
    return unique.size === roleKeys.size && answer.roles.every(row => roleKeys.has(row?.role) &&
      counts.every(key => count(row[key])) &&
      counts.reduce((total, key) => total + row[key], 0) === answer.main_copies);
  }

  function mount({h, api, copy, scope, live}) {
    const status = h("p", {role: "status", "aria-live": "polite", "aria-atomic": "true"});
    const body = h("div", {});
    const {version, source, section, url, checkedOn, rows: referenceRows} = authoredReference;
    const reference = h("details", {class: "tam-guide-reference", "data-reference-version": version},
      h("summary", {}, copy("Starting ranges from one guide", "Richtwerte aus einem Guide")),
      h("p", {class: "note"}, copy(
        "An author’s starting point, not your deck counts, measured results, or a recommendation for 6–8 seats. Roles overlap; do not add them up.",
        "Ein Startpunkt des Autors, keine Ist-Zahlen, keine Messwerte und keine Empfehlung für 6–8 Sitze. Rollen überschneiden sich; nicht addieren.")),
      h("dl", {}, ...referenceRows.flatMap(([en, de, low, high]) =>
        [h("dt", {}, copy(en, de)), h("dd", {}, low + "–" + high)])),
      h("p", {class: "note"},
        h("a", {href: url, target: "_blank", rel: "noopener noreferrer", referrerPolicy: "no-referrer"},
          source + " · " + section),
        " · " + copy("Checked: ", "Geprüft: "),
        h("time", {datetime: checkedOn}, copy(checkedOn, checkedOn.split("-").reverse().join(".")))));
    const panel = h("section", {class: "tam-draft-roles"}, status, body, reference);
    let intent = 0, shown = null;

    function clear() {
      ++intent; shown = null; status.textContent = ""; body.replaceChildren(); reference.open = false;
    }

    function grid(rows, definitions, label) {
      const header = [copy("Role", "Rolle"), copy("Direct", "Direkt"), copy("Conditional", "Bedingt"),
        copy("Checked, no contribution", "Geprüft, kein Beitrag"), copy("Not checked", "Nicht geprüft")];
      return h("div", {class: "tam-role-table-frame", tabIndex: 0, role: "region", "aria-label": label},
        h("table", {"aria-label": label}, h("thead", {}, h("tr", {},
          ...header.map(label => h("th", {scope: "col"}, label)))),
        h("tbody", {}, ...definitions.map(([key, en, de]) => {
          const row = rows.get(key);
          return h("tr", {}, h("th", {scope: "row"}, copy(en, de)),
            ...counts.map(field => {
              const unknown = row[field] === 0 && row.unassessed > 0 &&
                (field === "direct" || field === "conditional");
              return h("td", unknown ? {"aria-label": copy("Not established", "Nicht belegt")} : {},
                unknown ? "–" : String(row[field]));
            }));
        }))));
    }

    function show(answer) {
      const source = answer.basis === "working_draft"
        ? copy("Current draft", "Aktueller Entwurf")
        : copy("Saved revision", "Gespeicherte Fassung");
      status.textContent = source + " · " + answer.main_copies + " " +
        copy("card copies excluding the commander", "Kartenkopien ohne Commander");
      if (answer.main_copies === 0) {
        body.replaceChildren(h("p", {}, copy("Only Tam is in this list so far.", "Bisher steht nur Tam in dieser Liste.")));
        return;
      }
      const rows = new Map(answer.roles.map(row => [row.role, row]));
      const notes = h("p", {class: "note"}, copy(
        "Counts describe known roles, not card availability, five simultaneous colors, or recommended targets. A card can fill several roles; do not add them up.",
        "Die Zahlen zählen belegte Rollen, keine Verfügbarkeit, keine fünf Farben gleichzeitig und keine Zielwerte. Eine Karte kann mehrere Rollen erfüllen; die Zahlen nicht addieren."));
      const walker = h("p", {}, copy("Distinct printed walker types: ", "Verschiedene gedruckte Walker-Typen: ") +
        (answer.walker_subtypes.fixed.join(", ") || "–") +
        (answer.walker_subtypes.face_dependent.length
          ? copy(" · Depending on face: ", " · Abhängig von der Kartenseite: ") +
            answer.walker_subtypes.face_dependent.join(", ")
          : ""));
      const [foundation, support] = groups;
      const name = group => copy(group[0], group[1]);
      body.replaceChildren(notes, h("h3", {}, name(foundation)), grid(rows, foundation[2], name(foundation)),
        walker, h("details", {}, h("summary", {}, name(support)), grid(rows, support[2], name(support))));
    }

    async function recheck({retry = false} = {}) {
      if (!live()) {
        if (shown !== null || reference.open) clear();
        return;
      }
      const current = capture(scope());
      if (!current) {
        clear();
        status.textContent = copy("The deck is changing. Wait for the current variant.",
          "Der Entwurf ändert sich gerade. Warte auf die aktuelle Variante.");
        return;
      }
      if (!retry && current.key === shown) return;
      shown = current.key;
      const request = ++intent;
      const fresh = () => live() && panel.isConnected && request === intent &&
        capture(scope())?.key === current.key;
      status.textContent = copy("Checking this deck…", "Diese Liste wird geprüft…");
      body.replaceChildren();
      try {
        const answer = await api("/api/tam/draft-roles?" + new URLSearchParams(current.target));
        if (!fresh()) return;
        if (!verified(answer, current.target)) throw new Error("Unconfirmed deck roles");
        show(answer);
      } catch (error) {
        if (!fresh()) return;
        status.textContent = error?.status === 409
          ? copy("The variant changed. Reload the deck before checking again.",
            "Die Variante wurde geändert. Lade die Liste neu, bevor du sie erneut prüfst.")
          : copy("Role coverage is unavailable for this variant.",
            "Die Rollenabdeckung ist für diese Variante nicht verfügbar.");
        if (error?.status !== 409) body.append(h("button", {type: "button", class: "small",
          onclick: () => { if (fresh()) recheck({retry: true}); }},
        copy("Try again", "Erneut versuchen")));
      }
    }
    return {panel, recheck, clear};
  }

  return {mount};
})();
