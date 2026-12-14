"use strict";
// BUILD: a second, local slice of the existing filtered pool. Counts identify
// matches (not inclusion rates). Neither the deck nor the order ever changes.
const StudioFinderFocus = (() => {
  const has = (card, ...roles) => Array.isArray(card.roles) && roles.some((key) => card.roles.includes(key));
  const oracle = (card) => String(card.oracle_text ?? card.text ?? "");
  const mana = (card) => has(card, "ramp", "mana_dork", "mana_rock", "land_ramp")
    || (!/\bland\b/i.test(card.type_line || "") && /\badd (?:\{|one mana|two mana|three mana)|\bplay an additional land\b|\bsearch your library for [^.\n]*\bland cards?\b[^.\n]*\bonto the battlefield\b/i.test(oracle(card)));
  const landfall = (card) => has(card, "landfall")
    || /\blandfall\b|\bwhenever (?:a land|one or more lands) enters?(?: the battlefield)? under your control\b/i.test(oracle(card));
  const draw = (card) => has(card, "card_draw", "card_advantage")
    || /\bdraw (?:a card\b|[^.,;\n]{1,28} cards?\b)/i.test(oracle(card));
  const walkers = (card) => /\bplaneswalker\b/i.test(card.type_line || "");
  const proliferate = (card) => /\bproliferate\b/i.test(oracle(card));

  function choices(commander, copy) {
    const ramp = { key: "mana", label: copy("Ramp & mana", "Ramp & Mana"), test: mana,
      note: copy("Check when the mana becomes available and which colours it covers.",
        "Prüfe, wann das Mana verfügbar ist und welche Farben es abdeckt.") };
    if (commander === "Chulane, Teller of Tales") return [
      ramp,
      { key: "landfall", label: "Landfall", test: landfall,
        note: copy("Check whether each land triggers the ability or only the first one does.",
          "Prüfe, ob jedes Land die Fähigkeit auslöst oder nur das erste.") },
      { key: "draw", label: copy("Draw & value", "Kartennachschub"), test: draw,
        note: copy("Check who draws and what the effect costs. A draw trigger is not always a net gain.",
          "Achte darauf, wer zieht und was du abgeben musst. Ziehen allein ist kein Kartenvorteil.") },
    ];
    if (commander === "Tam, the Possibility") return [
      ramp,
      { key: "walkers", label: "Planeswalker", test: walkers,
        note: copy("Check what the first activation gives you, even if the walker leaves play.",
          "Was bringt die erste Aktivierung, auch wenn der Planeswalker danach das Spiel verlässt?") },
      { key: "proliferate", label: copy("Proliferate", "Wucherung"), test: proliferate,
        note: copy("Look for counters already in play. Proliferate does not place the first one.",
          "Prüfe, wo bereits Marken liegen. Wucherung legt nicht die erste Marke.") },
    ];
    return [];
  }

  function mount({ host, commander, copy, h, refresh, scope, switchScope }) {
    const facets = choices(commander, copy);
    if (!facets.length) return null;
    const all = { key: "", label: copy("All", "Alle"), test: () => true };
    const options = [all, ...facets];
    let active = all;
    const restore = (key) => { active = options.find((item) => item.key === key) || all; };
    function choose(key) {
      restore(key === active.key ? "" : key);
      refresh();
    }
    const group = (label, buttons) => h("div", {
      class: "focus-group", role: "group", "aria-label": label,
    }, ...buttons);
    const attributes = { type: "button", "aria-pressed": "false", "aria-controls": "pool-body" };
    const controls = options.map((item) => {
      const count = h("span", { class: "focus-count" });
      const button = h("button", { ...attributes, dataset: { plan: item.key }, onclick: () => choose(item.key) }, item.label, " ", count);
      return { item, button, count };
    });
    const advice = h("span", { class: "focus-advice" });
    const summary = h("span", { role: "status", class: "focus-summary" });
    const stock = [
      ["free", copy("Available copies", "Freie Exemplare")],
      ["missing", copy("Other candidates", "Weitere Kandidaten")],
    ].map(([key, label]) => h("button", { ...attributes, dataset: { stock: key }, onclick: async () => {
      if (host.getAttribute("aria-busy") === "true") return;
      host.setAttribute("aria-busy", "true");
      summary.textContent = copy("Loading selection…", "Auswahl wird geladen…");
      try { await switchScope(key); } finally { host.removeAttribute("aria-busy"); }
    } }, label));
    const guide = h("a", {
      href: "curated_view/index.html#idea-" + (commander === "Tam, the Possibility" ? "tam" : "chulane"),
      target: "_blank", rel: "noopener noreferrer",
    }, commander === "Tam, the Possibility"
      ? copy("Compare mana sources · B3 / 6 seats ↗", "Manaquellen vergleichen · B3 / 6 Spieler ↗")
      : copy("Compare landfall · B3 / 6 seats ↗", "Landfall vergleichen · B3 / 6 Spieler ↗"));
    host.replaceChildren(
      h("div", { class: "focus-row" },
        group(copy("Collection", "Sammlung"), stock),
        group(copy("Match by role, type or Oracle text", "Nach Rolle, Typ oder Oracle-Text filtern"), controls.map(({ button }) => button)),
        guide),
      h("div", { class: "focus-line" }, summary, advice));
    host.hidden = false;
    function apply(rows, invalid) {
      const { free, missing } = scope();
      stock[0].setAttribute("aria-pressed", String(free));
      stock[1].setAttribute("aria-pressed", String(missing));
      let selected = rows;
      for (const { item, button, count } of controls) {
        const matches = item === all ? rows : rows.filter(item.test);
        if (item === active) selected = matches;
        button.setAttribute("aria-pressed", String(item === active));
        count.textContent = invalid ? "–" : String(matches.length);
      }
      summary.textContent = invalid ? copy("Check your search", "Suche prüfen")
        : missing ? copy("No confirmed copies · budget unverified", "Kein Bestand belegt · Budget ungeprüft")
        : copy("Matches by role, type or Oracle text", "Treffer nach Rolle, Typ oder Oracle-Text");
      advice.textContent = invalid ? "" : active.note || copy("Explore alternatives even with a full deck.",
        "Auch bei vollem Deck kannst du Alternativen finden.");
      return selected;
    }
    return {
      apply, restore, key: () => active.key, label: () => active === all ? "" : active.label,
      clear: () => choose(""), matches: (card) => active.test(card),
    };
  }
  return { mount, choices };
})();
