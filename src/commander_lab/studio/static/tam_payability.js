"use strict";

// Mana payment V1 (Refs #2278): one explicit hypothetical scenario, three
// outcomes, witness allocation. Build analysis only -- not a rules engine
// (XMage stays the sole rules authority), no probability, no simulation, no
// freely entered costs. payable needs a witness; not_payable only when every
// selected resource is fully modelled; otherwise unknown. Additive unknown
// modes never disprove an independent witness, but a not-proven-additive
// (replacing) type change such as Blood Moon's single-colour one downgrades
// positives to unknown too, and casting Tam while she is on the board is
// invalid_input.
const StudioTamPayability = (() => {
  const COLORS = "WUBRG";
  const TAM_COST = "{1}{G}{U}";
  const ACTIVATION_COST = "{W}{U}{B}{R}{G}";
  // Hard search bounds: an exhausted budget is unknown, never a
  // negative and never an unbounded UI freeze (Refs #2278).
  const MAX_RESOURCES = 32;
  const MAX_SEARCH_NODES = 30000;
  const MAX_GENERIC = 30;
  const MAX_PIPS = 20;
  const MAX_AMOUNT = 20;
  const MAX_TAX = 20;
  // Budget-exhaustion sentinel (identity-compared, never shown).
  const SEARCH_LIMIT = {};

  function parseCost(cost) {
    if (typeof cost !== "string") return null;
    const text = cost.trim();
    if (!text) return null;
    let generic = 0;
    const pips = {};
    for (const match of text.matchAll(/\{([^}]+)\}/g)) {
      const symbol = match[1];
      if (/^\d+$/.test(symbol)) generic += Number(symbol);
      else if ((symbol.length === 1 && COLORS.includes(symbol)) || symbol === "C") pips[symbol] = (pips[symbol] || 0) + 1;
      else return null; // hybrid/X/Phyrexian: unmodelled, never cheaper
    }
    if (text.replace(/\{[^}]+\}/g, "").trim()) return null;
    if (generic > MAX_GENERIC
      || Object.values(pips).reduce((sum, n) => sum + n, 0) > MAX_PIPS) return null;
    return {generic, pips};
  }

  const unit = (owner, source, colors, restriction = null) =>
    ({owner, source, colors: new Set(colors), restriction});

  // Stated board/legendary colours, or null when not stated validly:
  // a string ("GU") is not a colour list and a list carrying a
  // non-colour entry is not a trustworthy exhaustive statement.
  function statedColors(value) {
    if (!Array.isArray(value)) return null;
    const colors = new Set();
    for (const entry of value) {
      if (typeof entry !== "string" || entry.length !== 1 || !COLORS.includes(entry))
        return null;
      colors.add(entry);
    }
    return colors;
  }

  // Tam is a green/blue legendary creature: on the board her colours
  // union into Plaza/Tender/Elder board colours (tamColors "GU").
  function registryOptions(resource, landPlayed = null, tamColors = "") {
    const {id, name} = resource;
    // Registered cards with further unmodelled printed modes report
    // unknown so a negative stays unknown (Lantern granted ability,
    // Glistening Sphere corrupted mode).
    if (["Command Tower", "Arcane Signet"].includes(name))
      return {options: [[unit(id, name, COLORS)]], paid: 0};
    if (name === "Chromatic Lantern" || name === "Glistening Sphere")
      return {options: [[unit(id, name, COLORS)]], paid: 0, unknown: true};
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
    if (name === "River of Tears") {
      // Mandatory replacement: {B} instead if a land was played this
      // turn. Exact only with the land-play fact stated as a boolean;
      // a string/unknown fact proves nothing, never a proven {U}.
      if (typeof landPlayed !== "boolean")
        return {options: [], paid: 0, unknown: true};
      return {options: [[unit(id, name, landPlayed ? "B" : "U")]], paid: 0};
    }
    if (name === "Gemstone Caverns") {
      // Mandatory replacement, tri-state like River: with a luck
      // counter any colour and never {C}; without it exactly {C};
      // unstated proves nothing, never a proven {C}.
      if (resource.luckCounter === true)
        return {options: [[unit(id, name, COLORS)]], paid: 0};
      if (resource.luckCounter === false)
        return {options: [[unit(id, name, "")]], paid: 0};
      return {options: [], paid: 0, unknown: true};
    }
    if (name === "Cascading Cataracts")
      return {options: [Array.from({length: 5}, () => unit(id, name, COLORS))], paid: 5,
        freeOptions: [[unit(id, name, "")]]};
    if (name === "Plaza of Heroes") {
      // Third mode: one mana of any colour among legendary
      // permanents you control (unrestricted). Exact only with the
      // legendary colours stated; without them negatives stay
      // unknown instead of silently dropping the mode. Tam on the
      // board unions her G/U into the stated colours; unstated, her
      // colours alone are a proven subset.
      const options = [[unit(id, name, "")], [unit(id, name, COLORS, "legendary")]];
      const legendary = statedColors(resource.legendaryColors);
      if (!legendary) {
        if (tamColors) options.push([unit(id, name, tamColors)]);
        return {options, paid: 0, unknown: true};
      }
      const colors = [...COLORS].filter(c => legendary.has(c) || tamColors.includes(c)).join("");
      if (colors) options.push([unit(id, name, colors)]);
      return {options, paid: 0};
    }
    if (["Bloom Tender", "Faeburrow Elder"].includes(name)) {
      // The Tender is itself green, the Elder green and white: own
      // colours always count even when the stated board omits them;
      // Tam on the board unions her G/U the same way. Unstated board
      // colours: known own/Tam colours are a proven subset and the
      // negative stays unknown.
      const own = name === "Faeburrow Elder" ? "GW" : "G";
      const board = statedColors(resource.boardColors);
      if (!board) {
        const known = [...COLORS].filter(c => own.includes(c) || tamColors.includes(c));
        return {options: [known.map(c => unit(id, name, c))], paid: 0, unknown: true};
      }
      const colors = [...COLORS].filter(c =>
        own.includes(c) || tamColors.includes(c) || board.has(c));
      return {options: [colors.map(c => unit(id, name, c))], paid: 0};
    }
    return null;
  }

  function optionsFor(resource, landPlayed = null, tamColors = "") {
    if (resource.name === "Mycosynth Lattice") return {options: [], unknown: true};
    const registry = registryOptions(resource, landPlayed, tamColors);
    if (registry)
      return {options: [...registry.options.map(units => ({units, paid: registry.paid})),
        ...(registry.freeOptions || []).map(units => ({units, paid: 0}))],
        unknown: Boolean(registry.unknown)};
    const options = [];
    let unknown = !(resource.modes || []).length;
    for (const mode of resource.modes || []) {
      // A colour list must be a list of colours and the restriction
      // a known target: invalid input is unknown, never widened or
      // narrowed into a proven mode.
      const stated = statedColors(mode.colors);
      const colors = stated ? [...COLORS].filter(c => stated.has(c)) : [];
      const restriction = mode.restriction ?? null;
      if (!stated || (restriction !== null
        && !["planeswalker", "legendary", "other_spell"].includes(restriction)))
        unknown = true;
      else if ((mode.kind === "free" || mode.kind === "cast_only") && colors.length) {
        // The parser sets amount only for colourless modes, so a real
        // free/cast-only mode carries none and its quantity is
        // unmodelled: one unit may prove a positive, never an
        // exhaustive negative. Only amount exactly one is exact.
        if (mode.amount === null || mode.amount === undefined
          || (Number.isSafeInteger(mode.amount) && mode.amount > 1)) {
          options.push({units: [unit(resource.id, resource.name, colors.join(""), restriction)], paid: 0});
          unknown = true;
        } else if (mode.amount === 1)
          options.push({units: [unit(resource.id, resource.name, colors.join(""), restriction)], paid: 0});
        else unknown = true;
      } else if (mode.kind === "colorless" && Number.isSafeInteger(mode.amount)
        && mode.amount >= 1 && mode.amount <= MAX_AMOUNT)
        options.push({units: Array.from({length: mode.amount},
          () => unit(resource.id, resource.name, "", restriction)), paid: 0});
      else if (mode.kind === "chosen_on_entry"
        && typeof resource.chosenColor === "string" && resource.chosenColor.length === 1
        && COLORS.includes(resource.chosenColor)) {
        options.push({units: [unit(resource.id, resource.name, resource.chosenColor, restriction)], paid: 0});
        if (mode.amount !== 1) unknown = true; // quantity gap, as free
      } else if (mode.kind === "substitution") continue;
      else unknown = true;
    }
    return {options, unknown};
  }

  // A static mode that may replace, not merely add, production: only
  // an every-basic-land-type change (type_change with all five
  // colours, Dryad/Leyline) is proven additive from the mode alone.
  // Blood Moon's single colour, a subset, an empty/invalid colour
  // list carry no "in addition" proof (Urborg/Yavimaya parse the
  // same), so positives downgrade to unknown. Static: tapped or not.
  function hasReplacingStatic(resources) {
    return resources.some(resource => resource.name === "Blood Moon"
      || (resource.modes || []).some(mode => {
        if (mode.kind !== "type_change") return false;
        const stated = statedColors(mode.colors);
        return !stated || stated.size !== COLORS.length;
      }));
  }

  function substitutionPurposes(resources) {
    const purposes = new Set();
    for (const resource of resources) {
      // Static ability: tapped / summoning-sick still converts.
      if (resource.name === "Mycosynth Lattice") continue;
      for (const mode of resource.modes || []) {
        if (mode.kind !== "substitution") continue;
        if (!statedColors(mode.colors)?.size) continue; // invalid: no conversion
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

  // Paid-mode inputs are slots owned by the paid resource: only
  // unrestricted mana from a strictly earlier-sequenced resource may
  // pay them (seed proof; restricted mana is never washed through).
  function assign(units, payments, inputs, substitution, ranks, budget) {
    const slots = [];
    for (const payment of payments)
      for (const [color, count] of Object.entries(payment.pips).sort())
        for (let i = 0; i < count; i++) slots.push({payment, color, inputOwner: null});
    for (const payment of payments)
      for (let i = 0; i < payment.generic; i++)
        slots.push({payment, color: null, inputOwner: null});
    for (const [owner, count] of inputs)
      for (let i = 0; i < count; i++) slots.push({payment: null, color: null, inputOwner: owner});
    const used = units.map(() => false);
    const witness = [];
    const label = (payment, color) => {
      if (!payment) return "paid-mode input";
      const purpose = {cast_tam: "cast Tam", cast_walker: "cast planeswalker",
        activation: "Tam activation"}[payment.purpose];
      return color ? `${purpose} {${color}}` : `${purpose} generic`;
    };
    const search = index => {
      budget.nodes -= 1;
      if (budget.nodes < 0) throw SEARCH_LIMIT;
      if (index === slots.length) return true;
      const {payment, color, inputOwner} = slots[index];
      const tried = new Set();
      for (let i = 0; i < units.length; i++) {
        const u = units[i];
        if (used[i]) continue;
        const signature = `${[...COLORS].filter(c => u.colors.has(c)).join("")}|${u.restriction}|${ranks.get(u.owner) ?? -1}`;
        if (tried.has(signature)) continue;
        tried.add(signature);
        if (inputOwner !== null) {
          if (u.restriction) continue;
          if ((ranks.get(u.owner) ?? -1) >= ranks.get(inputOwner)) continue;
        } else if (payment && !eligible(u, payment)) continue;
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

  // Lazy permutations: materialising every order first (11 paid
  // modes = 11! arrays) would bypass the search budget entirely.
  function* permutations(items) {
    if (items.length <= 1) { yield items; return; }
    for (let i = 0; i < items.length; i++)
      for (const rest of permutations([...items.slice(0, i), ...items.slice(i + 1)]))
        yield [items[i], ...rest];
  }

  function scenarioPayments({goal, walkerCost, walkerLegendary, commanderTax, tamState}) {
    // An unknown goal or Tam state, or a non-integer tax, is unmodelled.
    if (!["command_zone", "on_board", "on_board_unable"].includes(tamState)) return null;
    if (goal === "cast_tam" && tamState !== "command_zone") return null;
    if (!Number.isSafeInteger(commanderTax) || commanderTax < 0
      || commanderTax > MAX_TAX) return null;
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
    commanderTax = 0, tamState = "command_zone", unknownEffects = false,
    landPlayed = null}) {
    const unknown = reason => ({outcome: "unknown", reason, witness: [], remaining: []});
    // Casting Tam while she is already on the board contradicts the
    // fixed scenario: invalid_input, never a payable witness.
    if (!["command_zone", "on_board", "on_board_unable"].includes(tamState)
      || (goal === "cast_tam" && tamState !== "command_zone"))
      return unknown("invalid_input");
    if (new Set(resources.map(r => r.id)).size !== resources.length)
      return unknown("duplicate_resource");
    if (unknownEffects) return unknown("unknown_effects");
    if (hasReplacingStatic(resources)) return unknown("replacing_static");
    const payments = scenarioPayments({goal, walkerCost, walkerLegendary, commanderTax, tamState});
    if (!payments) return unknown("unmodelled_cost");
    if (payments.some(p => p.purpose === "activation")) {
      if (tamState === "command_zone") return unknown("tam_not_on_board");
      if (tamState === "on_board_unable")
        return {outcome: "not_payable", reason: "tam_unable_to_tap", witness: [], remaining: []};
    }
    const available = resources.filter(r => !r.tapped && !r.unableToTap);
    if (available.length > MAX_RESOURCES) return unknown("search_limit");
    const substitution = substitutionPurposes(resources);
    const tamColors = tamState === "on_board" || tamState === "on_board_unable" ? "GU" : "";
    // Invalid tri-state input is a missing fact, never a truthy one.
    const landFact = typeof landPlayed === "boolean" ? landPlayed : null;
    // Tapped/unable resources produce nothing, but a static modifier
    // on one (Lantern granted ability, Lattice, amplification,
    // type/colour change) applies regardless of tap state and keeps
    // a negative unknown. Exact substitution stays modelled.
    let hasUnknown = resources.some(resource => (resource.tapped || resource.unableToTap)
      && (["Chromatic Lantern", "Mycosynth Lattice"].includes(resource.name)
        || (resource.modes || []).some(mode =>
          ["granted", "type_change", "color_change", "amplification"].includes(mode.kind))));
    const perResource = available.map(resource => {
      const {options, unknown: resourceUnknown} = optionsFor(resource, landFact, tamColors);
      hasUnknown = hasUnknown || resourceUnknown;
      return [...options, {units: [], paid: 0}];
    });
    const budget = {nodes: MAX_SEARCH_NODES};
    // Iterative product with budget; producing options come first so a
    // witness is found before combinations that use nothing.
    const choice = new Array(perResource.length);
    try {
      const visit = index => {
        budget.nodes -= 1;
        if (budget.nodes < 0) throw SEARCH_LIMIT;
        if (index === perResource.length) {
          const units = choice.flatMap(option => option.units);
          const inputs = choice.flatMap((option, i) =>
            option.paid ? [[available[i].id, option.paid]] : []);
          for (const order of permutations(inputs.map(([owner]) => owner))) {
            budget.nodes -= 1;
            if (budget.nodes < 0) throw SEARCH_LIMIT;
            const ranks = new Map(order.map((owner, rank) => [owner, rank]));
            const assigned = assign(units, payments, inputs, substitution, ranks, budget);
            if (assigned) return assigned;
          }
          return null;
        }
        for (const option of perResource[index]) {
          choice[index] = option;
          const found = visit(index + 1);
          if (found) return found;
        }
        return null;
      };
      const assigned = visit(0);
      if (assigned) return {outcome: "payable", reason: "witness", ...assigned};
    } catch (error) {
      if (error === SEARCH_LIMIT) return unknown("search_limit");
      throw error;
    }
    return hasUnknown ? unknown("unmodelled_modes")
      : {outcome: "not_payable", reason: "exhaustive", witness: [], remaining: []};
  }

  // Collapsible section for the existing deck view. Resources come from the
  // caller's explicit scenario selection plus explicitly
  // assumed basic lands; state is transient, nothing is saved or fetched.
  function mountSection({h, copy, getResources, getWalkers, canChange = () => true}) {
    const details = h("details", {class: "tam-payability"});
    const summary = h("summary", {}, copy("Check deck · Mana payment", "Deck prüfen · Mana-Zahlbarkeit"));
    const body = h("div", {class: "tam-pay-body"});
    const output = h("div", {});
    details.append(summary, body);
    const defaults = () => ({goal: "cast_tam", tamState: "command_zone", tax: 0, walkerId: null,
      landPlayed: "unknown", luckCounter: "unknown",
      basics: {Plains: 0, Island: 0, Swamp: 0, Mountain: 0, Forest: 0},
      tapped: new Set(), confirmed: false});
    const state = defaults();
    const basicColor = {Plains: "W", Island: "U", Swamp: "B", Mountain: "R", Forest: "G"};

    // Bind to the actual catalog face/cost, not its position in the selector.
    // The scenario owner may clear walkerId before requesting a refresh.
    const targetKey = card => JSON.stringify([card.id, card.name, card.header, card.manaCost, card.legendary]);
    let selectedTarget = null, confirmation = null, generation = 0, outputVersion = 0;
    const validCount = (value, max) => Number.isSafeInteger(value) && value >= 0 && value <= max;

    function draw(outputOnly = false) {
      // Numeric edits immediately remove the witness, without replacing the input under the cursor.
      const current = outputOnly ? generation : ++generation;
      const version = ++outputVersion;
      const change = (update, numeric = false) => event => {
        if (current !== generation) return;
        if (!canChange()) {
          if (current === generation) draw(); // Restore a hidden control changed by a delayed event.
          return;
        }
        if (update(event.target) !== false) draw(numeric);
      };
      const countInput = (value, max, assign) => {
        const edit = change(target => {
          const raw = target.value;
          const count = typeof raw === "string" && /^[0-9]+$/.test(raw) ? Number(raw) : NaN;
          const next = validCount(count, max) ? count : String(raw ?? "");
          if (next === value) return false; // Native change after input: keep the current checkbox.
          value = next;
          assign(next);
        }, true);
        return h("input", {type: "number", min: "0", max: String(max), step: "1", required: true,
          value: String(value), oninput: edit, onchange: edit});
      };
      const invalidCounts = !validCount(state.tax, MAX_TAX) ||
        Object.values(state.basics).some(count => !validCount(count, 5));
      const walkers = getWalkers();
      const walkerGoal = state.goal === "cast_walker" || state.goal === "walker_and_activation";
      const walker = walkers.find(card => card.id === state.walkerId && targetKey(card) === selectedTarget);
      if (!walker) state.walkerId = null;
      const missingTarget = walkerGoal && !walker;
      // Only pre-payment permanents can supply mana. The selected spell
      // is not on the board yet, even for the combined activation goal.
      const spell = walkerGoal ? walker : null;
      if (spell) state.tapped.delete(spell.id);
      const cards = getResources().filter(card => !spell || card.id !== spell.id);
      const resources = [];
      for (const [name, count] of Object.entries(invalidCounts ? {} : state.basics))
        for (let i = 0; i < count; i++)
          resources.push({id: `${name}-${i + 1}`, name,
            modes: [{kind: "free", colors: [basicColor[name]], restriction: null}]});
      for (const card of cards)
        resources.push({id: card.id, name: card.name, modes: card.manaModes,
          tapped: state.tapped.has(card.id),
          luckCounter: card.name === "Gemstone Caverns"
            ? (state.luckCounter === "unknown" ? null : state.luckCounter === "yes") : null});
      const inputs = {resources, goal: state.goal, tamState: state.tamState,
        landPlayed: state.landPlayed === "unknown" ? null : state.landPlayed === "yes",
        commanderTax: state.tax, walkerCost: walkerGoal ? walker?.manaCost : null,
        walkerLegendary: walkerGoal && Boolean(walker?.legendary)};
      // Discard on the first change, even if a later edit restores the old values.
      const scenario = JSON.stringify([inputs, state.walkerId, state.luckCounter]);
      if (invalidCounts || missingTarget || confirmation !== scenario) confirmation = null;
      state.confirmed = confirmation !== null;
      const result = check({...inputs, unknownEffects: !state.confirmed});
      function outcomeText() {
        if (invalidCounts) return copy(
          "Unknown – enter whole numbers: 0–5 per basic land and 0–20 for commander tax.",
          "Unbekannt – ganze Zahlen eingeben: 0–5 pro Standardland und 0–20 für die Commander-Steuer.");
        if (missingTarget) return selectedTarget
          ? copy("Selected planeswalker is no longer available. Choose and confirm a target again.",
              "Der gewählte Planeswalker ist nicht mehr verfügbar. Ziel neu wählen und bestätigen.")
          : copy("Choose a planeswalker in the scenario to check its cost.",
              "Wähle einen Planeswalker im Szenario, um seine Kosten zu prüfen.");
        if (result.reason === "unknown_effects")
          return copy("Confirm this scenario to check the payment.", "Bestätige dieses Szenario für die Prüfung.");
        if (result.reason === "invalid_input")
          return copy("Invalid scenario – Tam is already on the board and cannot be cast",
            "Ungültiges Szenario – Tam ist bereits im Spiel und kann nicht gewirkt werden");
        if (result.reason === "tam_not_on_board") return copy(
          "Unknown – activation requires Tam on the battlefield. Check Tam’s location in this scenario.",
          "Unbekannt – für die Aktivierung muss Tam im Spiel sein. Prüfe Tams Zone im Szenario.");
        if (result.reason === "tam_unable_to_tap") return copy(
          "Not payable under these assumptions – Tam is tapped or unable to tap.",
          "Unter diesen Annahmen nicht zahlbar – Tam ist getappt oder kann nicht tappen.");
        if (result.reason === "search_limit") return copy(
          "Unknown – search limit reached. Try a smaller scenario.",
          "Unbekannt – Suchgrenze erreicht. Probiere ein kleineres Szenario.");
        if (result.reason === "unmodelled_cost") return copy(
          "Unknown – this cost is not supported by the payment check.",
          "Unbekannt – die Zahlungsprüfung unterstützt diese Kosten nicht.");
        if (result.reason === "duplicate_resource") return copy(
          "Unknown – the same mana source appears twice. Check the scenario.",
          "Unbekannt – dieselbe Manaquelle ist doppelt vorhanden. Prüfe das Szenario.");
        if (result.reason === "replacing_static")
          return copy("Unknown – a replacing land-type change (e.g. Blood Moon) is unmodelled",
            "Unbekannt – eine ersetzende Landtypänderung (z. B. Blood Moon) ist nicht modelliert");
        return {
          payable: copy("Payable under these assumptions", "Unter diesen Annahmen zahlbar"),
          not_payable: copy("Not payable under these assumptions",
            "Unter diesen Annahmen nicht zahlbar"),
          unknown: copy("Unknown – missing state or mana modes",
            "Unbekannt – Angaben oder Mana-Modi fehlen"),
        }[result.outcome];
      }
      const select = (label, value, options, onchange) => h("label", {},
        label, h("select", {onchange: change(target => onchange(target.value))},
          ...options.map(([v, text, disabled]) => h("option",
            {value: v, selected: v === value ? true : null,
              disabled: disabled ? true : null}, text))));
      if (!outputOnly) body.replaceChildren(...[
        h("p", {class: "note"}, copy(
          `Selected scenario cards plus assumed basics (up to ${MAX_RESOURCES} active sources in total). Available and untapped unless marked. No unmodelled effects. Hypothetical mana payment only, not a full board, legality or probability check.`,
          `Gewählte Szenariokarten plus angenommene Standardländer (insgesamt bis zu ${MAX_RESOURCES} aktive Quellen). Verfügbar und ungetappt, außer markiert. Keine unmodellierten Effekte. Nur hypothetische Manazahlung, keine Prüfung des ganzen Boards, der Spiellegalität oder Wahrscheinlichkeit.`)),
        walkerGoal ? h("p", {class: "note"}, copy(
          "The planeswalker you cast is not a mana source. For both costs together, count only mana available before casting, not abilities after it resolves.",
          "Der gewirkte Planeswalker ist keine Manaquelle. Auch für beide Kosten zusammen zählt nur Mana vor dem Wirken, nicht seine Fähigkeiten nach der Verrechnung.")) : null,
        select(copy("Goal", "Ziel"), state.goal, [
          // Tam on the board cannot be cast: the contradictory
          // combination is not selectable (and check() still
          // answers invalid_input if state ever holds it).
          ["cast_tam", copy("Cast Tam", "Tam wirken"), state.tamState !== "command_zone"],
          ["cast_walker", copy("Cast planeswalker", "Planeswalker wirken")],
          ["activation", copy("Activate Tam", "Tam aktivieren")],
          ["walker_and_activation", copy("Walker + activation", "Planeswalker + Aktivierung")],
        ], value => { state.goal = value; }),
        select(copy("Tam", "Tam"), state.tamState, [
          ["command_zone", copy("In command zone", "In der Kommandozone")],
          ["on_board", copy("On board, able to tap", "Im Spiel, kann tappen"),
            state.goal === "cast_tam"],
          ["on_board_unable", copy("On board, tapped / unable to tap", "Im Spiel, getappt / kann nicht tappen"),
            state.goal === "cast_tam"],
        ], value => { state.tamState = value; }),
        select(copy("Land played this turn", "Land in diesem Zug gespielt"), state.landPlayed, [
          ["unknown", copy("Unknown", "Unbekannt")],
          ["yes", copy("Yes", "Ja")],
          ["no", copy("No", "Nein")],
        ], value => { state.landPlayed = value; }),
        select(copy("Gemstone Caverns luck counter", "Gemstone Caverns Glückszähler"),
          state.luckCounter, [
            ["unknown", copy("Unknown", "Unbekannt")],
            ["yes", copy("Yes", "Ja")],
            ["no", copy("No", "Nein")],
          ], value => { state.luckCounter = value; }),
        walkerGoal && walkers.length ? select(copy("Planeswalker", "Planeswalker"),
          state.walkerId || "", [["", copy("Choose a planeswalker", "Planeswalker wählen"), true],
            ...walkers.map(card => [card.id, `${card.name} ${card.manaCost}`])],
          value => {
            const chosen = walkers.find(card => card.id === value);
            if (!chosen) return;
            state.walkerId = value;
            selectedTarget = targetKey(chosen);
          }) : null,
        h("label", {}, copy("Assumed commander tax", "Angenommene Commander-Steuer"),
          countInput(state.tax, MAX_TAX, value => { state.tax = value; })),
        ...Object.keys(state.basics).map(name => h("label", {},
          `${copy("Assumed", "Angenommen")} ${name}`,
          countInput(state.basics[name], 5, value => { state.basics[name] = value; }))),
        ...cards.map(card => h("label", {},
          h("input", {type: "checkbox", checked: state.tapped.has(card.id) ? true : null,
            onchange: change(target => {
              if (target.checked) state.tapped.add(card.id);
              else state.tapped.delete(card.id);
            })}),
          `${card.name} ${copy("tapped / unable", "getappt / kann nicht tappen")}`)),
        output,
      ].filter(Boolean));
      output.replaceChildren(...[
        h("label", {},
          h("input", {type: "checkbox", checked: state.confirmed ? true : null,
            disabled: invalidCounts || missingTarget ? true : null,
            onchange: change(target => {
              if (version !== outputVersion) return false;
              confirmation = target.checked ? scenario : null;
            })}),
          copy("Use only selected resources and stated effects",
            "Nur die gewählten Ressourcen und angegebenen Effekte berücksichtigen")),
        h("p", {role: "status", "aria-live": "polite"}, outcomeText()),
        result.witness.length ? h("ul", {}, ...result.witness.map(entry =>
          h("li", {}, `${entry.resource} ${entry.produces} → ${entry.pays}`))) : null,
        result.remaining.length ? h("p", {class: "note"},
          `${copy("Remaining", "Übrig")}: ${result.remaining.join(", ")}`) : null,
      ].filter(Boolean));
    }
    draw();
    // Scope change resets the whole hypothetical scenario: assumed
    // basics, tax, tapped marks and the confirmation never leak into
    // another deck/branch/revision.
    const reset = () => {
      selectedTarget = confirmation = null;
      Object.assign(state, defaults());
      draw();
    };
    return {details, refresh: draw, reset, state};
  }

  return {check, parseCost, mountSection, MAX_RESOURCES};
})();
