"use strict";

// Mana payment V1 (Refs #2278): one explicit hypothetical scenario, three
// outcomes, witness allocation. Build analysis only -- not a rules engine,
// no probability, no simulation, no freely entered costs. Mirrors
// tam_payability.py; unknown modes never prove or disprove a payment.
const StudioTamPayability = (() => {
  const COLORS = "WUBRG";
  const TAM_COST = "{1}{G}{U}";
  const ACTIVATION_COST = "{W}{U}{B}{R}{G}";

  function parseCost(cost) {
    const text = String(cost || "").trim();
    if (!text) return null;
    let generic = 0;
    const pips = {};
    for (const match of text.matchAll(/\{([^}]+)\}/g)) {
      const symbol = match[1];
      if (/^\d+$/.test(symbol)) generic += Number(symbol);
      else if (COLORS.includes(symbol) || symbol === "C") pips[symbol] = (pips[symbol] || 0) + 1;
      else return null; // hybrid/X/Phyrexian: unmodelled, never cheaper
    }
    if (text.replace(/\{[^}]+\}/g, "").trim()) return null;
    return {generic, pips};
  }

  const unit = (owner, source, colors, restriction = null) =>
    ({owner, source, colors: new Set(colors), restriction});

  function registryOptions(resource) {
    const {id, name} = resource;
    if (["Command Tower", "Arcane Signet", "Chromatic Lantern", "Glistening Sphere"].includes(name)) return {options: [[unit(id, name, COLORS)]], paid: 0};
    if (name === "Interplanar Beacon") {
      const options = [];
      for (let i = 0; i < 5; i++) for (let j = i + 1; j < 5; j++)
        options.push([unit(id, name, COLORS[i], "planeswalker"),
          unit(id, name, COLORS[j], "planeswalker")]);
      return {options, paid: 1, freeOptions: [[unit(id, name, "")]]};
    }
    if (name === "Gilded Lotus")
      return {options: [...COLORS].map(c => [unit(id, name, c), unit(id, name, c), unit(id, name, c)]), paid: 0};
    if (name === "Delighted Halfling")
      return {options: [[unit(id, name, "")], [unit(id, name, COLORS, "legendary")]], paid: 0};
    const basicColor = {Plains: "W", Island: "U", Swamp: "B", Mountain: "R", Forest: "G"};
    const basicName = name.replace(/^Snow-Covered /, "");
    if (basicColor[basicName]) return {options: [[unit(id, name, basicColor[basicName])]], paid: 0};
    if (name === "River of Tears")
      return {options: [[unit(id, name, "U")]], paid: 0, unknown: true};
    if (name === "Cascading Cataracts")
      return {options: [Array.from({length: 5}, () => unit(id, name, COLORS))], paid: 5};
    if (["Bloom Tender", "Faeburrow Elder", "Plaza of Heroes"].includes(name)) {
      if (!Array.isArray(resource.boardColors)) return {options: [], paid: 0, unknown: true};
      const colors = [...COLORS].filter(c => resource.boardColors.includes(c));
      if (name === "Plaza of Heroes")
        return {options: [...(colors.length ? [[unit(id, name, colors.join(""), "legendary")]] : []),
          [unit(id, name, "")]], paid: 0};
      return {options: colors.length ? [colors.map(c => unit(id, name, c))] : [],
        paid: 0, unknown: !colors.length};
    }
    return null;
  }

  function optionsFor(resource) {
    if (resource.name === "Mycosynth Lattice") return {options: [], unknown: true};
    const registry = registryOptions(resource);
    if (registry)
      return {options: [...registry.options.map(units => ({units, paid: registry.paid})),
        ...(registry.freeOptions || []).map(units => ({units, paid: 0}))],
        unknown: Boolean(registry.unknown)};
    const options = [];
    let unknown = !(resource.modes || []).length;
    for (const mode of resource.modes || []) {
      const colors = [...COLORS].filter(c => (mode.colors || []).includes(c));
      if ((mode.kind === "free" || mode.kind === "cast_only") && colors.length && mode.amount === 1)
        options.push({units: [unit(resource.id, resource.name, colors.join(""), mode.restriction)], paid: 0});
      else if (mode.kind === "colorless" && Number.isSafeInteger(mode.amount) && mode.amount > 0)
        options.push({units: Array.from({length: mode.amount},
          () => unit(resource.id, resource.name, "", mode.restriction)), paid: 0});
      else if (mode.kind === "chosen_on_entry" && COLORS.includes(resource.chosenColor || ""))
        options.push({units: [unit(resource.id, resource.name, resource.chosenColor, mode.restriction)], paid: 0});
      else if (mode.kind === "substitution") continue;
      else unknown = true;
    }
    return {options, unknown};
  }

  function substitutionPurposes(resources) {
    const purposes = new Set();
    for (const resource of resources) {
      if (resource.tapped || resource.unableToTap || resource.name === "Mycosynth Lattice") continue;
      for (const mode of resource.modes || []) {
        if (mode.kind !== "substitution") continue;
        if (!mode.restriction) ["cast_tam", "cast_walker", "activation"].forEach(p => purposes.add(p));
        else if (mode.restriction === "planeswalker") purposes.add("cast_walker");
        else if (mode.restriction === "legendary") purposes.add("cast_tam");
      }
    }
    return purposes;
  }

  const eligible = (u, payment) => !u.restriction
    || (u.restriction === "planeswalker" && payment.purpose === "cast_walker")
    || (u.restriction === "legendary" && (payment.purpose === "cast_tam"
      || (payment.purpose === "cast_walker" && payment.legendary)));

  function assign(units, payments, inputs, substitution) {
    const slots = [];
    for (const payment of payments)
      for (const [color, count] of Object.entries(payment.pips).sort())
        for (let i = 0; i < count; i++) slots.push({payment, color});
    for (const payment of payments)
      for (let i = 0; i < payment.generic; i++) slots.push({payment, color: null});
    for (let i = 0; i < inputs; i++) slots.push({payment: null, color: null});
    const used = units.map(() => false);
    const witness = [];
    const label = (payment, color) => {
      if (!payment) return "paid-mode input";
      const purpose = {cast_tam: "cast Tam", cast_walker: "cast planeswalker",
        activation: "Tam activation"}[payment.purpose];
      return color ? `${purpose} {${color}}` : `${purpose} generic`;
    };
    const search = index => {
      if (index === slots.length) return true;
      const {payment, color} = slots[index];
      for (let i = 0; i < units.length; i++) {
        const u = units[i];
        if (used[i] || (payment && !eligible(u, payment))) continue;
        if (color === "C" && u.colors.size) continue;
        if (color && color !== "C" && !u.colors.has(color)
          && !(payment && substitution.has(payment.purpose))) continue;
        used[i] = true;
        witness.push({resource: u.source,
          produces: color && u.colors.has(color) ? color
            : ([...COLORS].filter(c => u.colors.has(c)).join("") || "C"),
          pays: label(payment, color)});
        if (search(index + 1)) return true;
        witness.pop();
        used[i] = false;
      }
      return false;
    };
    if (!search(0)) return null;
    return {witness, remaining: units.filter((_, i) => !used[i])
      .map(u => `${u.source} ${[...COLORS].filter(c => u.colors.has(c)).join("") || "C"}`)};
  }

  function scenarioPayments({goal, walkerCost, walkerLegendary, commanderTax, tamState}) {
    if (!Number.isSafeInteger(commanderTax) || commanderTax < 0) return null;
    const payments = [];
    if (goal === "cast_tam") {
      const cost = parseCost(TAM_COST);
      payments.push({purpose: "cast_tam", generic: cost.generic + commanderTax,
        pips: cost.pips, legendary: true});
    }
    if (goal === "cast_walker" || goal === "walker_and_activation") {
      const cost = walkerCost ? parseCost(walkerCost) : null;
      if (!cost) return null;
      const discount = tamState === "on_board" || tamState === "on_board_unable" ? 1 : 0;
      payments.push({purpose: "cast_walker", generic: Math.max(0, cost.generic - discount),
        pips: cost.pips, legendary: Boolean(walkerLegendary)});
    }
    if (goal === "activation" || goal === "walker_and_activation") {
      const cost = parseCost(ACTIVATION_COST);
      payments.push({purpose: "activation", generic: 0, pips: cost.pips});
    }
    return payments.length ? payments : null;
  }

  function check({resources, goal, walkerCost = null, walkerLegendary = false,
    commanderTax = 0, tamState = "command_zone", unknownEffects = false}) {
    const unknown = reason => ({outcome: "unknown", reason, witness: [], remaining: []});
    if (new Set(resources.map(r => r.id)).size !== resources.length)
      return unknown("duplicate_resource");
    if (unknownEffects) return unknown("unknown_effects");
    const payments = scenarioPayments({goal, walkerCost, walkerLegendary, commanderTax, tamState});
    if (!payments) return unknown("unmodelled_cost");
    if (payments.some(p => p.purpose === "activation")) {
      if (tamState === "command_zone") return unknown("tam_not_on_board");
      if (tamState === "on_board_unable")
        return {outcome: "not_payable", reason: "tam_unable_to_tap", witness: [], remaining: []};
    }
    const available = resources.filter(r => !r.tapped && !r.unableToTap);
    const substitution = substitutionPurposes(available);
    let hasUnknown = false;
    const perResource = available.map(resource => {
      const {options, unknown: resourceUnknown} = optionsFor(resource);
      hasUnknown = hasUnknown || resourceUnknown;
      return [{units: [], paid: 0}, ...options];
    });
    const combinations = perResource.reduce(
      (acc, options) => acc.flatMap(prefix => options.map(option => [...prefix, option])), [[]]);
    for (const choice of combinations) {
      const units = choice.flatMap(option => option.units);
      const inputs = choice.reduce((sum, option) => sum + option.paid, 0);
      const selfFunded = choice.some((option, index) => option.paid
        && units.filter(u => u.owner !== available[index].id).length < option.paid);
      if (selfFunded) continue;
      const assigned = assign(units, payments, inputs, substitution);
      if (assigned) return {outcome: "payable", reason: "witness", ...assigned};
    }
    return hasUnknown ? unknown("unmodelled_modes")
      : {outcome: "not_payable", reason: "exhaustive", witness: [], remaining: []};
  }

  // Collapsible section for the existing deck view. Resources come from the
  // caller's explicit selection (pinned comparison cards) plus explicitly
  // assumed basic lands; state is transient, nothing is saved or fetched.
  function mountSection({h, copy, getResources, getWalkers}) {
    const details = h("details", {class: "tam-payability"});
    const summary = h("summary", {}, copy("Check deck · Mana payment", "Deck prüfen · Mana-Zahlbarkeit"));
    const body = h("div", {class: "tam-pay-body"});
    details.append(summary, body);
    const state = {goal: "cast_tam", tamState: "command_zone", tax: 0,
      basics: {Plains: 0, Island: 0, Swamp: 0, Mountain: 0, Forest: 0}, tapped: new Set(), confirmed: false};
    const basicColor = {Plains: "W", Island: "U", Swamp: "B", Mountain: "R", Forest: "G"};

    function draw() {
      const resources = [];
      for (const [name, count] of Object.entries(state.basics))
        for (let i = 0; i < count; i++)
          resources.push({id: `${name}-${i + 1}`, name,
            modes: [{kind: "free", colors: [basicColor[name]], restriction: null}]});
      for (const card of getResources())
        resources.push({id: card.id, name: card.name, modes: card.manaModes,
          tapped: state.tapped.has(card.id)});
      const walker = getWalkers().find(card => card.id === state.walkerId) || getWalkers()[0];
      const result = check({resources, goal: state.goal, tamState: state.tamState,
        commanderTax: state.tax, unknownEffects: !state.confirmed, walkerCost: walker?.manaCost || null,
        walkerLegendary: Boolean(walker?.legendary)});
      const outcomeText = {
        payable: copy("Payable under these assumptions", "Unter diesen Annahmen zahlbar"),
        not_payable: copy("Not payable under these assumptions",
          "Unter diesen Annahmen nicht zahlbar"),
        unknown: copy("Unknown – missing state or mana modes",
          "Unbekannt – Angaben oder Mana-Modi fehlen"),
      }[result.outcome];
      const select = (label, value, options, onchange) => h("label", {},
        label, h("select", {onchange: event => { onchange(event.target.value); draw(); }},
          ...options.map(([v, text]) => h("option",
            {value: v, selected: v === value ? true : null}, text))));
      body.replaceChildren(...[
        h("p", {class: "note"}, copy(
          "One hypothetical scenario: selected resources are available and untapped unless marked. No unmodelled effects. Hypothetical mana payment, not a legality or probability claim.",
          "Ein hypothetisches Szenario: gewählte Ressourcen sind verfügbar und ungetappt, außer markiert. Keine unmodellierten Effekte. Hypothetische Manazahlung, keine Spiellegalitäts- oder Wahrscheinlichkeitsaussage.")),
        select(copy("Goal", "Ziel"), state.goal, [
          ["cast_tam", copy("Cast Tam", "Tam wirken")],
          ["cast_walker", copy("Cast planeswalker", "Planeswalker wirken")],
          ["activation", copy("Activate Tam", "Tam aktivieren")],
          ["walker_and_activation", copy("Walker + activation", "Planeswalker + Aktivierung")],
        ], value => { state.goal = value; }),
        select(copy("Tam", "Tam"), state.tamState, [
          ["command_zone", copy("In command zone", "In der Kommandozone")],
          ["on_board", copy("On board, able to tap", "Im Spiel, kann tappen")],
          ["on_board_unable", copy("On board, tapped / unable to tap", "Im Spiel, getappt / kann nicht tappen")],
        ], value => { state.tamState = value; }),
        getWalkers().length ? select(copy("Planeswalker", "Planeswalker"),
          walker?.id || "", getWalkers().map(card => [card.id, `${card.name} ${card.manaCost || ""}`]),
          value => { state.walkerId = value; }) : null,
        h("label", {}, copy("Assumed commander tax", "Angenommene Commander-Steuer"),
          h("input", {type: "number", min: "0", max: "20", value: String(state.tax),
            onchange: event => {
              state.tax = Math.max(0, Math.min(20, Number(event.target.value) || 0)); draw();
            }})),
        ...Object.keys(state.basics).map(name => h("label", {},
          `${copy("Assumed", "Angenommen")} ${name}`,
          h("input", {type: "number", min: "0", max: "9", value: String(state.basics[name]),
            onchange: event => {
              state.basics[name] = Math.max(0, Math.min(9, Number(event.target.value) || 0)); draw();
            }}))),
        ...getResources().map(card => h("label", {},
          h("input", {type: "checkbox", checked: state.tapped.has(card.id) ? true : null,
            onchange: event => {
              if (event.target.checked) state.tapped.add(card.id);
              else state.tapped.delete(card.id);
              draw();
            }}),
          `${card.name} ${copy("tapped / unable", "getappt / kann nicht tappen")}`)),
        h("label", {},
          h("input", {type: "checkbox", checked: state.confirmed ? true : null,
            onchange: event => { state.confirmed = event.target.checked; draw(); }}),
          copy("Use only selected resources and stated effects",
            "Nur die gewählten Ressourcen und angegebenen Effekte berücksichtigen")),
        h("p", {role: "status", "aria-live": "polite"}, outcomeText),
        result.witness.length ? h("ul", {}, ...result.witness.map(entry =>
          h("li", {}, `${entry.resource} ${entry.produces} → ${entry.pays}`))) : null,
        result.remaining.length ? h("p", {class: "note"},
          `${copy("Remaining", "Übrig")}: ${result.remaining.join(", ")}`) : null,
      ].filter(Boolean));
    }
    draw();
    return {details, refresh: draw};
  }

  return {check, parseCost, mountSection};
})();
