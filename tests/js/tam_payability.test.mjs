import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const code = fs.readFileSync(
  new URL("../../src/commander_lab/studio/static/tam_payability.js", import.meta.url), "utf8");
const {check, parseCost, mountSection} = vm.runInNewContext(code + "\nStudioTamPayability", {});

const basic = (name, color, extra = {}) => ({id: `${name}-${extra.n || 1}`, name,
  modes: [{kind: "free", colors: [color], restriction: null}], ...extra});
const BASICS = [basic("Plains", "W"), basic("Island", "U"), basic("Swamp", "B"),
  basic("Mountain", "R"), basic("Forest", "G")];
const solRing = {id: "Sol Ring", name: "Sol Ring",
  modes: [{kind: "colorless", colors: [], restriction: null, amount: 2}]};

test("five basics pay the activation; one Command Tower does not", () => {
  const result = check({resources: BASICS, goal: "activation", tamState: "on_board"});
  assert.equal(result.outcome, "payable");
  assert.equal(result.witness.length, 5);
  const tower = {id: "Command Tower", name: "Command Tower",
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  assert.equal(check({resources: [tower], goal: "activation", tamState: "on_board"}).outcome,
    "not_payable");
});

test("cast Tam with Forest, Island, Sol Ring leaves one colourless", () => {
  const result = check({resources: [basic("Forest", "G"), basic("Island", "U"), solRing],
    goal: "cast_tam"});
  assert.equal(result.outcome, "payable");
  assert.deepEqual([...result.remaining], ["Sol Ring C"]);
});

test("tapped Tam and tapped resources cannot pay; unknown stays unknown", () => {
  assert.equal(check({resources: BASICS, goal: "activation",
    tamState: "on_board_unable"}).outcome, "not_payable");
  assert.equal(check({resources: BASICS.map(r => ({...r, tapped: true})),
    goal: "activation", tamState: "on_board"}).outcome, "not_payable");
  const granted = {id: "Cryptolith Rite", name: "Cryptolith Rite",
    modes: [{kind: "granted", colors: [..."WUBRG"], restriction: null}]};
  assert.equal(check({resources: [granted], goal: "activation", tamState: "on_board"}).outcome,
    "unknown");
  assert.equal(check({resources: BASICS, goal: "activation", tamState: "command_zone"}).outcome,
    "unknown");
});

test("Beacon distinct colours, no self-funding; Oath substitution", () => {
  const beacon = {id: "Interplanar Beacon", name: "Interplanar Beacon",
    modes: [{kind: "paid", colors: [..."WUBRG"], restriction: "planeswalker"}]};
  assert.equal(check({resources: [beacon, solRing], goal: "cast_walker",
    walkerCost: "{W}{U}", tamState: "on_board"}).outcome, "payable");
  assert.equal(check({resources: [beacon], goal: "cast_walker",
    walkerCost: "{W}{U}", tamState: "on_board"}).outcome, "not_payable");
  const oath = {id: "Oath of Nissa", name: "Oath of Nissa",
    modes: [{kind: "substitution", colors: [..."WUBRG"], restriction: "planeswalker"}]};
  const forests = [basic("Forest", "G"), basic("Forest", "G", {n: 2})];
  assert.equal(check({resources: [oath, ...forests], goal: "cast_walker",
    walkerCost: "{1}{W}{U}", tamState: "on_board"}).outcome, "payable");
});

test("joint budget, duplicate ids, unmodelled costs", () => {
  assert.equal(check({resources: BASICS, goal: "walker_and_activation",
    walkerCost: "{1}{U}{U}", tamState: "on_board"}).outcome, "not_payable");
  const more = [...BASICS, basic("Island", "U", {n: 2}), basic("Island", "U", {n: 3})];
  assert.equal(check({resources: more, goal: "walker_and_activation",
    walkerCost: "{1}{U}{U}", tamState: "on_board"}).outcome, "payable");
  assert.equal(check({resources: [basic("Forest", "G"), basic("Forest", "G")],
    goal: "cast_tam"}).outcome, "unknown");
  assert.equal(parseCost("{X}{U}"), null);
  assert.deepEqual({...parseCost("{1}{G}{U}").pips}, {G: 1, U: 1});
});


test("two paid modes cannot bootstrap; restricted mana is not washed", () => {
  const beacon = id => ({id, name: "Interplanar Beacon",
    modes: [{kind: "paid", colors: [..."WUBRG"], restriction: "planeswalker"}]});
  assert.equal(check({resources: [beacon("a"), beacon("b")], goal: "cast_walker",
    walkerCost: "{W}{U}{B}{R}", tamState: "on_board"}).outcome, "not_payable");
  assert.equal(check({resources: [beacon("a"), beacon("b"), basic("Forest", "G")],
    goal: "cast_walker", walkerCost: "{W}{U}{B}{R}", tamState: "on_board"}).outcome,
    "not_payable");
  assert.equal(check({resources: [beacon("a"), beacon("b"),
    basic("Forest", "G"), basic("Forest", "G", {n: 2})], goal: "cast_walker",
    walkerCost: "{W}{U}{B}{R}", tamState: "on_board"}).outcome, "payable");
  const drone = {id: "Cultivator Drone", name: "Cultivator Drone",
    modes: [{kind: "colorless", colors: [], restriction: "other_spell", amount: 1}]};
  assert.equal(check({resources: [beacon("a"), drone], goal: "cast_walker",
    walkerCost: "{W}{U}", tamState: "on_board"}).outcome, "not_payable");
});

test("registry keeps unmodelled modes unknown; Cataracts exact, Plaza positive", () => {
  const lantern = {id: "Chromatic Lantern", name: "Chromatic Lantern",
    modes: [{kind: "free", colors: [..."WUBRG"], restriction: null},
      {kind: "granted", colors: [..."WUBRG"], restriction: null}]};
  assert.equal(check({resources: [lantern], goal: "activation",
    tamState: "on_board"}).outcome, "unknown");
  const sphere = {id: "Glistening Sphere", name: "Glistening Sphere",
    modes: [{kind: "free", colors: [..."WUBRG"], restriction: null}]};
  assert.equal(check({resources: [sphere], goal: "activation",
    tamState: "on_board"}).outcome, "unknown");
  const cataracts = {id: "Cascading Cataracts", name: "Cascading Cataracts",
    modes: [{kind: "paid", colors: [..."WUBRG"], restriction: null}]};
  assert.equal(check({resources: [cataracts], goal: "cast_walker",
    walkerCost: "{C}", tamState: "on_board"}).outcome, "payable");
  const plaza = {id: "Plaza of Heroes", name: "Plaza of Heroes",
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  assert.equal(check({resources: [plaza, basic("Forest", "G"), basic("Island", "U")],
    goal: "cast_tam"}).outcome, "payable");
});

test("bounded search, tapped substitution, parser modes without amount", () => {
  const many = BASICS.flatMap(b => Array.from({length: 9},
    (_, i) => basic(b.name, b.modes[0].colors[0], {n: i + 1})));
  const bounded = check({resources: many, goal: "activation", tamState: "on_board"});
  assert.equal(bounded.outcome, "unknown");
  assert.equal(bounded.reason, "search_limit");
  // Paid-mode orderings are charged lazily: 11 Beacons hit the bound
  // instead of materialising 11! orders.
  const beacons = Array.from({length: 11}, (_, i) => ({id: `beacon-${i}`,
    name: "Interplanar Beacon",
    modes: [{kind: "paid", colors: [..."WUBRG"], restriction: "planeswalker"}]}));
  const started = Date.now();
  const paidBounded = check({resources: beacons, goal: "cast_walker",
    walkerCost: "{W}{U}", tamState: "on_board"});
  assert.ok(Date.now() - started < 5000);
  assert.equal(paidBounded.outcome, "unknown");
  assert.equal(paidBounded.reason, "search_limit");
  // Bloom Tender is itself green even when the stated board omits it.
  const tender = {id: "Bloom Tender", name: "Bloom Tender", boardColors: ["U"],
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  assert.equal(check({resources: [tender], goal: "cast_walker",
    walkerCost: "{G}{U}", tamState: "on_board"}).outcome, "payable");
  const elder = {id: "Faeburrow Elder", name: "Faeburrow Elder", boardColors: [],
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  assert.equal(check({resources: [elder], goal: "cast_walker",
    walkerCost: "{G}", tamState: "on_board"}).outcome, "payable");
  const oath = {id: "Oath of Nissa", name: "Oath of Nissa", tapped: true,
    modes: [{kind: "substitution", colors: [..."WUBRG"], restriction: "planeswalker"}]};
  assert.equal(check({resources: [oath, basic("Forest", "G"), basic("Forest", "G", {n: 2})],
    goal: "cast_walker", walkerCost: "{1}{W}{U}", tamState: "on_board"}).outcome, "payable");
  const dual = {id: "Hallowed Fountain", name: "Hallowed Fountain",
    modes: [{kind: "free", colors: ["W", "U"], restriction: null}]};
  assert.equal(check({resources: [dual, basic("Island", "U"), basic("Swamp", "B"),
    basic("Mountain", "R"), basic("Forest", "G")], goal: "activation",
    tamState: "on_board"}).outcome, "payable");
});

test("scenario reset clears assumed state; walker list is planeswalkers only", () => {
  const node = () => ({children: [], append(...kids) { this.children.push(...kids); },
    replaceChildren(...kids) { this.children = kids; }});
  const h = (tag, props, ...kids) => Object.assign(node(), {tag, props, kids});
  const section = mountSection({h, copy: en => en,
    getResources: () => [], getWalkers: () => []});
  section.state.basics.Forest = 5;
  section.state.tax = 4;
  section.state.confirmed = true;
  section.state.tapped.add("x");
  section.state.landPlayed = "yes";
  section.state.luckCounter = "yes";
  section.reset();
  assert.equal(section.state.landPlayed, "unknown");
  assert.equal(section.state.luckCounter, "unknown");
  assert.equal(section.state.basics.Forest, 0);
  assert.equal(section.state.tax, 0);
  assert.equal(section.state.confirmed, false);
  assert.equal(section.state.tapped.size, 0);
  const abilities = fs.readFileSync(new URL(
    "../../src/commander_lab/studio/static/tam_abilities.js", import.meta.url), "utf8");
  assert.match(abilities, /card\.planeswalker && card\.manaCost/);
  assert.match(abilities, /payability\?\.reset\(\)/);
});

test("River land-play tri-state, Plaza legendary colours, Elder own colours", () => {
  const river = {id: "River of Tears", name: "River of Tears",
    modes: [{kind: "free", colors: ["U"], restriction: null},
      {kind: "conditional", colors: ["B"], restriction: null}]};
  const resources = [river, basic("Forest", "G"), solRing];
  assert.equal(check({resources, goal: "cast_tam"}).outcome, "unknown");
  assert.equal(check({resources, goal: "cast_tam", landPlayed: false}).outcome, "payable");
  assert.equal(check({resources, goal: "cast_tam", landPlayed: true}).outcome, "not_payable");
  assert.equal(check({resources: [river], goal: "cast_walker", walkerCost: "{B}",
    tamState: "on_board", landPlayed: true}).outcome, "payable");
  assert.equal(check({resources: [river], goal: "cast_walker", walkerCost: "{B}",
    tamState: "on_board", landPlayed: false}).outcome, "not_payable");
  const basics = [basic("Plains", "W"), basic("Swamp", "B"),
    basic("Mountain", "R"), basic("Forest", "G")];
  const plaza = {id: "Plaza of Heroes", name: "Plaza of Heroes", legendaryColors: ["G", "U"],
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  assert.equal(check({resources: [plaza, ...basics], goal: "activation",
    tamState: "on_board"}).outcome, "payable");
  const unstated = {id: "Plaza of Heroes", name: "Plaza of Heroes",
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  // Tam herself (G/U legendary, on board) is a proven subset.
  assert.equal(check({resources: [unstated, ...basics], goal: "activation",
    tamState: "on_board"}).outcome, "payable");
  assert.equal(check({resources: [unstated, ...basics], goal: "cast_walker",
    walkerCost: "{U}"}).outcome, "unknown");
  const elder = {id: "Faeburrow Elder", name: "Faeburrow Elder", boardColors: [],
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  assert.equal(check({resources: [elder], goal: "cast_walker", walkerCost: "{G}{W}",
    tamState: "on_board"}).outcome, "payable");
});

test("Tam colours union into Plaza/Tender/Elder; Gemstone tri-state", () => {
  const tender = {id: "Bloom Tender", name: "Bloom Tender", boardColors: ["R"],
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  assert.equal(check({resources: [tender], goal: "cast_walker",
    walkerCost: "{R}{G}{U}", tamState: "on_board"}).outcome, "payable");
  assert.equal(check({resources: [tender], goal: "cast_walker",
    walkerCost: "{R}{G}{U}"}).outcome, "not_payable");
  const elder = {id: "Faeburrow Elder", name: "Faeburrow Elder", boardColors: [],
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  assert.equal(check({resources: [elder], goal: "cast_walker",
    walkerCost: "{G}{W}{U}", tamState: "on_board"}).outcome, "payable");
  assert.equal(check({resources: [elder], goal: "cast_walker",
    walkerCost: "{G}{W}{U}"}).outcome, "not_payable");
  const unstated = {id: "Bloom Tender", name: "Bloom Tender",
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  assert.equal(check({resources: [unstated], goal: "cast_walker",
    walkerCost: "{G}{U}", tamState: "on_board"}).outcome, "payable");
  assert.equal(check({resources: [unstated], goal: "cast_walker",
    walkerCost: "{W}", tamState: "on_board"}).outcome, "unknown");
  assert.equal(check({resources: [unstated], goal: "cast_walker",
    walkerCost: "{U}"}).outcome, "unknown");
  const gemstone = extra => ({id: "Gemstone Caverns", name: "Gemstone Caverns",
    modes: [{kind: "conditional", colors: [..."WUBRG"], restriction: null},
      {kind: "colorless", colors: [], restriction: null, amount: 1}], ...extra});
  assert.equal(check({resources: [gemstone({luckCounter: true})], goal: "cast_walker",
    walkerCost: "{W}", tamState: "on_board"}).outcome, "payable");
  assert.equal(check({resources: [gemstone({luckCounter: true})], goal: "cast_walker",
    walkerCost: "{C}", tamState: "on_board"}).outcome, "not_payable");
  assert.equal(check({resources: [gemstone({luckCounter: false})], goal: "cast_walker",
    walkerCost: "{C}", tamState: "on_board"}).outcome, "payable");
  assert.equal(check({resources: [gemstone({luckCounter: false})], goal: "cast_walker",
    walkerCost: "{W}", tamState: "on_board"}).outcome, "not_payable");
  for (const extra of [{}, {luckCounter: null}, {luckCounter: "yes"}])
    for (const walkerCost of ["{C}", "{W}"])
      assert.equal(check({resources: [gemstone(extra)], goal: "cast_walker",
        walkerCost, tamState: "on_board"}).outcome, "unknown");
});

test("free without amount, tapped statics, goal/tax/string validation", () => {
  const rock = mode => ({id: "Rock", name: "Rock",
    modes: [{kind: "free", colors: ["G"], restriction: null, ...mode}]});
  assert.equal(check({resources: [rock({})], goal: "cast_walker",
    walkerCost: "{G}", tamState: "on_board"}).outcome, "payable");
  assert.equal(check({resources: [rock({})], goal: "cast_walker",
    walkerCost: "{G}{G}", tamState: "on_board"}).outcome, "unknown");
  assert.equal(check({resources: [rock({amount: null})], goal: "cast_walker",
    walkerCost: "{G}{G}", tamState: "on_board"}).outcome, "unknown");
  assert.equal(check({resources: [rock({amount: 1})], goal: "cast_walker",
    walkerCost: "{G}{G}", tamState: "on_board"}).outcome, "not_payable");
  assert.equal(check({resources: [rock({amount: 3})], goal: "cast_walker",
    walkerCost: "{G}{G}{G}", tamState: "on_board"}).outcome, "unknown");
  for (const amount of [0, -1, "1", true, 1.5])
    assert.equal(check({resources: [rock({amount})], goal: "cast_walker",
      walkerCost: "{G}", tamState: "on_board"}).outcome, "unknown");
  const basics = [basic("Plains", "W"), basic("Island", "U"), basic("Swamp", "B"),
    basic("Mountain", "R")];
  const statics = [
    {id: "Chromatic Lantern", name: "Chromatic Lantern", tapped: true,
      modes: [{kind: "free", colors: [..."WUBRG"], restriction: null},
        {kind: "granted", colors: [..."WUBRG"], restriction: null}]},
    {id: "Mycosynth Lattice", name: "Mycosynth Lattice", tapped: true,
      modes: [{kind: "substitution", colors: [..."WUBRG"], restriction: null}]},
    {id: "Heartbeat of Spring", name: "Heartbeat of Spring", tapped: true,
      modes: [{kind: "amplification", colors: [], restriction: null}]},
    {id: "Cryptolith Rite", name: "Cryptolith Rite", unableToTap: true,
      modes: [{kind: "granted", colors: [..."WUBRG"], restriction: null}]},
  ];
  for (const modifier of statics)
    assert.equal(check({resources: [...basics, modifier], goal: "activation",
      tamState: "on_board"}).outcome, "unknown", modifier.name);
  assert.equal(check({resources: [...BASICS, statics[0]], goal: "activation",
    tamState: "on_board"}).outcome, "payable");
  const oath = {id: "Oath of Nissa", name: "Oath of Nissa", tapped: true,
    modes: [{kind: "substitution", colors: [..."WUBRG"], restriction: "planeswalker"}]};
  assert.equal(check({resources: [oath, basic("Forest", "G"), basic("Forest", "G", {n: 2})],
    goal: "activation", tamState: "on_board"}).outcome, "not_payable");
  // Goal, tax and Tam state are validated.
  for (const args of [{goal: "bogus"}, {goal: "cast_tam", commanderTax: 1.5},
    {goal: "cast_tam", commanderTax: true}, {goal: "cast_tam", commanderTax: "2"},
    {goal: "cast_tam", commanderTax: 21}, {goal: "activation", tamState: "bogus"}])
    assert.equal(check({resources: BASICS, ...args}).outcome, "unknown");
  // String tri-state / colour inputs are unstated, never truthy.
  const river = {id: "River of Tears", name: "River of Tears",
    modes: [{kind: "free", colors: ["U"], restriction: null},
      {kind: "conditional", colors: ["B"], restriction: null}]};
  for (const landPlayed of ["yes", "no", 1, 0])
    assert.equal(check({resources: [river], goal: "cast_walker", walkerCost: "{B}",
      tamState: "on_board", landPlayed}).outcome, "unknown");
  const tender = {id: "Bloom Tender", name: "Bloom Tender", boardColors: "GU",
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  assert.equal(check({resources: [tender], goal: "cast_walker",
    walkerCost: "{U}"}).outcome, "unknown");
  assert.equal(check({resources: [tender], goal: "cast_walker",
    walkerCost: "{G}"}).outcome, "payable");
  const plaza = {id: "Plaza of Heroes", name: "Plaza of Heroes", legendaryColors: "GU",
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  assert.equal(check({resources: [plaza, basic("Plains", "W"), basic("Swamp", "B"),
    basic("Forest", "G")], goal: "cast_walker", walkerCost: "{W}{B}{G}{U}"}).outcome,
    "unknown");
});

test("cast Tam while on board is invalid_input; UI blocks and explains it", () => {
  const resources = [basic("Forest", "G"), basic("Island", "U"), solRing];
  assert.equal(check({resources, goal: "cast_tam"}).outcome, "payable");
  for (const tamState of ["on_board", "on_board_unable"]) {
    const result = check({resources, goal: "cast_tam", tamState});
    assert.equal(result.outcome, "unknown", tamState);
    assert.equal(result.reason, "invalid_input", tamState);
    assert.equal(result.witness.length, 0);
  }
  assert.equal(check({resources: BASICS, goal: "activation",
    tamState: "on_board"}).outcome, "payable");
  // UI: contradictory options are disabled and a contradictory state
  // renders the invalid-scenario text, never "Payable".
  const node = () => ({children: [], append(...kids) { this.children.push(...kids); },
    replaceChildren(...kids) { this.children = kids; }});
  const h = (tag, props, ...kids) => Object.assign(node(), {tag, props, kids});
  const section = mountSection({h, copy: en => en,
    getResources: () => [], getWalkers: () => []});
  const texts = [];
  const options = [];
  const walk = item => {
    if (typeof item === "string") texts.push(item);
    else if (item && typeof item === "object") {
      if (item.tag === "option") options.push(item);
      [...(item.children || []), ...(item.kids || [])].forEach(walk);
    }
  };
  section.state.goal = "cast_tam";
  section.state.tamState = "on_board";
  section.state.confirmed = true;
  for (const name of Object.keys(section.state.basics)) section.state.basics[name] = 1;
  section.refresh();
  walk(section.details);
  assert.ok(texts.some(text => text.includes("Invalid scenario")), texts.join(" | "));
  assert.ok(!texts.some(text => text.includes("Payable under")), texts.join(" | "));
  assert.equal(options.find(o => o.props.value === "cast_tam").props.disabled, true);
  section.state.goal = "activation";
  options.length = 0;
  section.refresh();
  walk(section.details);
  assert.equal(options.find(o => o.props.value === "on_board").props.disabled, null);
  section.state.tamState = "command_zone";
  section.state.goal = "cast_tam";
  options.length = 0;
  section.refresh();
  walk(section.details);
  assert.equal(options.find(o => o.props.value === "on_board").props.disabled, true);
  assert.equal(options.find(o => o.props.value === "cast_tam").props.disabled, null);
});

test("replacing type change downgrades positives; additive statics do not", () => {
  const bloodMoon = {id: "Blood Moon", name: "Blood Moon",
    modes: [{kind: "type_change", colors: ["R"], restriction: null}]};
  for (const modifier of [bloodMoon, {...bloodMoon, tapped: true}]) {
    const result = check({resources: [...BASICS, modifier],
      goal: "activation", tamState: "on_board"});
    assert.equal(result.outcome, "unknown");
    assert.equal(result.reason, "replacing_static");
    assert.equal(result.witness.length, 0);
  }
  assert.equal(check({resources: [basic("Forest", "G"), basic("Island", "U"),
    solRing, bloodMoon], goal: "cast_tam"}).outcome, "unknown");
  assert.equal(check({resources: [...BASICS.slice(0, 4), bloodMoon],
    goal: "activation", tamState: "on_board"}).outcome, "unknown");
  // Subset/empty/invalid colour lists are not proven additive:
  // Urborg parses exactly like Blood Moon.
  for (const [name, colors] of [["Urborg, Tomb of Yawgmoth", ["B"]],
    ["Lush Growth", ["R", "G", "W"]], ["Unproven", []], ["Unproven", "R"]]) {
    const modifier = {id: name, name,
      modes: [{kind: "type_change", colors, restriction: null}]};
    const result = check({resources: [...BASICS, modifier],
      goal: "activation", tamState: "on_board"});
    assert.equal(result.outcome, "unknown", name);
    assert.equal(result.reason, "replacing_static", name);
  }
  const additive = [
    {id: "Dryad of the Ilysian Grove", name: "Dryad of the Ilysian Grove",
      modes: [{kind: "type_change", colors: [..."WUBRG"], restriction: null}]},
    {id: "Cryptolith Rite", name: "Cryptolith Rite",
      modes: [{kind: "granted", colors: [..."WUBRG"], restriction: null}]},
    {id: "Heartbeat of Spring", name: "Heartbeat of Spring",
      modes: [{kind: "amplification", colors: [], restriction: null}]},
    {id: "Leyline of the Guildpact", name: "Leyline of the Guildpact",
      modes: [{kind: "color_change", colors: [], restriction: null}]},
  ];
  for (const modifier of additive) {
    assert.equal(check({resources: [...BASICS, modifier],
      goal: "activation", tamState: "on_board"}).outcome, "payable", modifier.name);
    assert.equal(check({resources: [...BASICS.slice(0, 4), modifier],
      goal: "activation", tamState: "on_board"}).outcome, "unknown", modifier.name);
  }
});

test("unmodelled mana costs fail closed", () => {
  for (const cost of ["{WU}", "{UB}", "{WUBRG}", "{W/U}", "{U/P}", "{X}", "{²}", "{٢}",
    `{${"9".repeat(5000)}}`, ["{W}"]]) {
    assert.equal(parseCost(cost), null);
    assert.equal(check({resources: BASICS, goal: "cast_walker", walkerCost: cost}).outcome, "unknown");
  }
  const parsed = parseCost("{002}{W}{U}{B}{R}{G}{C}");
  assert.equal(parsed.generic, 2);
  assert.deepEqual({...parsed.pips}, {W: 1, U: 1, B: 1, R: 1, G: 1, C: 1});
});

test("confirmed scenarios distinguish commander state and input limits from missing mana", () => {
  for (const de of [false, true]) {
    const h = (tag, props, ...children) => ({tag, props, children,
      append(...kids) { this.children.push(...kids); },
      replaceChildren(...kids) { this.children = kids; }});
    let cards = [];
    const panel = mountSection({h, copy: (en, german) => de ? german : en,
      getResources: () => cards, getWalkers: () => []});
    const result = () => {
      panel.refresh();
      const output = panel.details.children.at(-1).children.at(-1);
      const confirm = output.children[0].children[0];
      confirm.props.onchange({target: {checked: true}});
      return panel.details.children.at(-1).children.at(-1).children[1].children[0];
    };
    panel.state.goal = "activation";
    assert.match(result(), de ? /Tam im Spiel/ : /Tam on the battlefield/);
    panel.state.tamState = "on_board_unable";
    assert.match(result(), de ? /getappt/ : /unable to tap/);
    panel.state.tamState = "on_board";
    assert.match(result(), de ? /nicht zahlbar/ : /^Not payable/);
    cards = Array.from({length: 33}, (_, i) => ({id: String(i), name: "Forest"}));
    assert.match(result(), de ? /Suchgrenze/ : /search limit/);
    cards = [cards[0], cards[0]];
    assert.match(result(), de ? /doppelt/ : /appears twice/);
  }
});

const mode = (kind, colors = [], restriction = null, extra = {}) =>
  ({kind, colors: [...colors], restriction, ...extra});
const card = (name, modes, extra = {}) => ({id: name, name, modes, ...extra});
const onBoard = (resources, goal = "activation", walkerCost = null, extra = {}) =>
  check({resources, goal, walkerCost, tamState: "on_board", ...extra}).outcome;
const walker = (resources, cost, extra = {}) => onBoard(resources, "cast_walker", cost, extra);
const forests = count => Array.from({length: count}, (_, i) => basic("Forest", "G", {n: i + 1}));

test("restricted and paid modes never pay what they may not", () => {
  const halfling = card("Delighted Halfling",
    [mode("colorless", "", null, {amount: 1}), mode("cast_only", "WUBRG", "legendary")]);
  assert.equal(check({resources: [halfling, basic("Island", "U"), solRing],
    goal: "cast_tam"}).outcome, "payable");
  assert.equal(onBoard([halfling, ...BASICS.slice(0, 4)]), "not_payable");
  assert.equal(check({resources: [basic("Forest", "G"), basic("Island", "U"), solRing],
    goal: "activation", tamState: "on_board"}).outcome, "not_payable");
  const beacon = card("Interplanar Beacon", [mode("paid", "WUBRG", "planeswalker")]);
  assert.equal(walker([beacon, solRing], "{W}{W}"), "not_payable");
  assert.equal(onBoard([beacon, solRing]), "not_payable");
  const drone = card("Cultivator Drone",
    [mode("colorless", "", "other_spell", {amount: 1})]);
  assert.equal(walker([beacon, drone, solRing], "{W}{U}"), "payable");
  const cataracts = card("Cascading Cataracts", [mode("paid", "WUBRG")]);
  assert.equal(onBoard([cataracts, ...forests(5)]), "payable");
  assert.equal(onBoard([cataracts, ...forests(4)]), "not_payable");
});

test("Oath, untapped or tapped, never pays the activation; tax and non-greedy assignment", () => {
  const oath = card("Oath of Nissa", [mode("substitution", "WUBRG", "planeswalker")]);
  assert.equal(walker(forests(2), "{1}{U}{U}"), "not_payable");
  assert.equal(onBoard([oath, ...BASICS.slice(0, 4), basic("Forest", "G", {n: 9})]), "payable");
  assert.equal(onBoard([oath, ...forests(2)]), "not_payable");
  const orrery = card("Chromatic Orrery",
    [mode("substitution", "WUBRG"), mode("colorless", "", null, {amount: 5})], {tapped: true});
  assert.equal(onBoard([orrery, ...forests(5)]), "payable");
  const tower = card("Command Tower", [mode("conditional")]);
  assert.equal(walker([tower, basic("Plains", "W")], "{W}{U}"), "payable");
  assert.equal(check({resources: [basic("Forest", "G"), basic("Forest", "G")],
    goal: "cast_tam"}).reason, "duplicate_resource");
  const tam = [basic("Forest", "G"), basic("Island", "U"), solRing];
  assert.equal(check({resources: tam, goal: "cast_tam", commanderTax: 1}).outcome, "payable");
  assert.equal(check({resources: tam, goal: "cast_tam", commanderTax: 2}).outcome, "not_payable");
  for (const args of [{goal: "cast_tam", commanderTax: -1}, {goal: "cast_walker", walkerCost: 123}])
    assert.equal(check({resources: tam, ...args}).outcome, "unknown");
  assert.equal(walker(BASICS, "{W}"), "payable");
});

test("unmodelled printed modes and quantities stay unknown", () => {
  const granted = card("Cryptolith Rite", [mode("granted", "WUBRG")]);
  assert.equal(onBoard(BASICS, "activation", null, {unknownEffects: true}), "unknown");
  assert.equal(onBoard([...BASICS, granted]), "payable");
  const lotus = card("Gilded Lotus", [mode("free", "WUBRG")]);
  assert.equal(walker([lotus], "{G}{G}{G}"), "payable");
  assert.equal(onBoard([lotus]), "not_payable");
  const nykthos = card("Nykthos, Shrine to Nyx", [mode("conditional")]);
  assert.equal(onBoard([nykthos]), "unknown");
  const lattice = card("Mycosynth Lattice", [mode("substitution", "WUBRG")]);
  assert.equal(onBoard([lattice, ...BASICS.slice(0, 4)]), "unknown");
  const hint = card("Unverified Rock", [mode("free", "WUBRG")]);
  assert.equal(check({resources: [hint], goal: "cast_tam"}).outcome, "unknown");
  const huge = card("Huge Rock", [mode("colorless", "", null, {amount: 999})]);
  assert.equal(check({resources: [huge], goal: "cast_tam"}).outcome, "unknown");
  const pillar = extra => card("Pillar of the Paruns",
    [mode("cast_only", "WUBRG", "other_spell", extra)]);
  assert.equal(onBoard([pillar({})]), "unknown");
  assert.equal(onBoard([pillar({amount: 1})]), "not_payable");
  const chosen = chosenColor => card("Chosen Land",
    [mode("chosen_on_entry", "WUBRG")], {chosenColor});
  assert.equal(walker([chosen("G")], "{G}{G}"), "unknown");
  assert.equal(walker([chosen("")], "{C}"), "unknown");
  const dryad = card("Dryad of the Ilysian Grove",
    [mode("type_change", "WUBRG")], {tapped: true});
  assert.equal(onBoard([...BASICS.slice(0, 4), dryad]), "unknown");
  assert.equal(onBoard([...BASICS.slice(0, 4), basic("Forest", "G", {tapped: true})]),
    "not_payable");
});

test("board and legendary colours: stated, unstated, empty and dirty", () => {
  const conditional = (name, extra = {}) => card(name, [mode("conditional")], extra);
  assert.equal(onBoard([conditional("Bloom Tender", {boardColors: ["G", "U"]})]), "not_payable");
  assert.equal(onBoard([conditional("Bloom Tender")]), "unknown");
  const sick = conditional("Bloom Tender", {boardColors: [..."WUBRG"], unableToTap: true});
  assert.equal(onBoard([sick]), "not_payable");
  assert.equal(walker([conditional("Bloom Tender", {boardColors: []})], "{W}"), "not_payable");
  assert.equal(walker([conditional("Bloom Tender", {boardColors: ["G", "X"]})], "{W}"),
    "unknown");
  assert.equal(check({resources: [conditional("Bloom Tender")], goal: "cast_walker",
    walkerCost: "{G}"}).outcome, "payable");
  assert.equal(walker([conditional("Plaza of Heroes")], "{W}", {walkerLegendary: true}),
    "payable");
  const basics = [basic("Plains", "W"), basic("Swamp", "B"),
    basic("Mountain", "R"), basic("Forest", "G")];
  const empty = conditional("Plaza of Heroes", {legendaryColors: []});
  assert.equal(onBoard([empty, ...basics]), "payable");
  assert.equal(check({resources: [empty, ...basics], goal: "cast_walker",
    walkerCost: "{U}"}).outcome, "not_payable");
  const red = conditional("Plaza of Heroes", {legendaryColors: ["R"]});
  assert.equal(walker([red, basics[0], basics[1], basics[3]], "{W}{B}{G}{U}"), "payable");
});
