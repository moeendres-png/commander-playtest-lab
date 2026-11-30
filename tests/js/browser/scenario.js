"use strict";
// SYNTHETIC but realistic seeded Commander game states for the PLAY page evidence shots.
// No engine is involved: this builds the same JSON shape the page receives as
// pending_decision.pilot_state (see tests/fixtures/boardclick_payloads.json). All names are invented.
const OWN_ID = "11111111-aaaa-4bbb-8ccc-000000000000";

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const CATALOGUE = {};
function reg(name, type, colour) { CATALOGUE[name] = { type_line: type, colour: colour || "#667" }; return name; }

const LANDS = [
  reg("Mossy Glade", "Land — Forest", "#2f7d4f"),
  reg("Ember Flats", "Land — Mountain", "#b2452f"),
  reg("Tidal Shore", "Land — Island", "#2f6fb0"),
  reg("Ashen Moor", "Land — Swamp", "#4d3f66"),
  reg("Sunlit Steppe", "Land — Plains", "#b8a24a"),
  reg("Crossroads Gate", "Land", "#7a6b55"),
];
const CREATURE_POOL = [
  ["Gravewalker Captain", "Creature — Zombie Knight", 3, 3, "#4d3f66"],
  ["Thornback Mauler", "Creature — Beast", 4, 4, "#2f7d4f"],
  ["Skyreef Drake", "Creature — Drake", 2, 3, "#2f6fb0"],
  ["Cinder Imp", "Creature — Imp", 2, 1, "#b2452f"],
  ["Dawnbringer Cleric", "Creature — Human Cleric", 2, 2, "#b8a24a"],
  ["Mire Tyrant", "Creature — Horror", 5, 5, "#3d4a3a"],
  ["Silverleaf Ranger", "Creature — Elf Archer", 2, 3, "#2f7d4f"],
  ["Obsidian Sentinel", "Artifact Creature — Golem", 4, 4, "#6b7488"],
  ["Stormcaller Adept", "Creature — Human Wizard", 1, 3, "#2f6fb0"],
  ["Ironhide Brute", "Creature — Ogre", 5, 3, "#b2452f"],
  ["Pale Wraith", "Creature — Spirit", 2, 2, "#8d95a8"],
  ["Hollow Stalker", "Creature — Horror", 3, 2, "#4d3f66"],
  ["Brightmane Lion", "Creature — Cat", 3, 2, "#b8a24a"],
  ["Rootbound Treefolk", "Creature — Treefolk", 6, 6, "#2f7d4f"],
];
for (const [n, t, , , c] of CREATURE_POOL) reg(n, t, c);
reg("Spirit Token", "Token Creature — Spirit", "#8d95a8");
reg("Stonehide Colossus", "Creature — Golem", "#6b7488");
reg("Mana Locket", "Artifact", "#7a6b55");
reg("Ward of Embers", "Enchantment", "#b2452f");
reg("Mystic Ledger", "Artifact", "#7a6b55");
reg("Spirit Choir", "Enchantment", "#8d95a8");
reg("Whispering Shade", "Creature — Shade", "#4d3f66");
reg("Moonlit Rite", "Instant", "#2f6fb0");
reg("Burnout Bolt", "Instant", "#b2452f");
reg("Verdant Surge", "Sorcery", "#2f7d4f");
reg("Council of Embers", "Sorcery", "#b2452f");
reg("Lantern Sprite", "Creature — Faerie", "#2f6fb0");
reg("Arcane Signet Replica", "Artifact", "#7a6b55");
reg("Mystery Morph", "Creature", "#222");
const COMMANDERS = {
  0: reg("Veyra, Dawn's Herald", "Legendary Creature — Angel", "#b8a24a"),
  1: reg("Krag, Mob Boss", "Legendary Creature — Goblin", "#b2452f"),
  2: reg("Nyssa of the Tide", "Legendary Creature — Merfolk", "#2f6fb0"),
  3: reg("Orrin, Grave Warden", "Legendary Creature — Zombie", "#4d3f66"),
  4: reg("Sylwen, Elder Root", "Legendary Creature — Elf", "#2f7d4f"),
  5: reg("Ketu, Iron Archon", "Legendary Artifact Creature — Construct", "#6b7488"),
};

function perm(ctl, name, o = {}) {
  const t = (CATALOGUE[name] || {}).type_line || "";
  const isCreature = t.includes("Creature");
  const p = {
    controller_id: ctl, face_down: Boolean(o.face_down), name, object_id: `obj-${perm.n++}`,
    power: isCreature ? (o.power ?? 0) : 0, tapped: Boolean(o.tapped), toughness: isCreature ? (o.toughness ?? 0) : 0,
  };
  if (o.damage) p.damage = o.damage;
  if (o.counters) p.counters = o.counters;
  if (o.owner_id) p.owner_id = o.owner_id;
  return p;
}
perm.n = 1;

function build(seatCount, seed) {
  const rnd = mulberry32(seed);
  const ids = Array.from({ length: seatCount }, (_, s) => (s === 0 ? OWN_ID : `op-${s}`));
  const players = [];
  for (let s = 0; s < seatCount; s += 1) {
    const ctl = ids[s];
    const bf = [];
    const landCount = s === 0 ? 9 : 5 + Math.floor(rnd() * 3);
    for (let i = 0; i < landCount; i += 1) {
      const nm = LANDS[(i + s) % (s === 0 ? 5 : 4)];
      bf.push(perm(ctl, nm, { tapped: i % 3 === 1 }));
    }
    const creatureCount = s === 0 ? 12 : 5 + Math.floor(rnd() * 4);
    for (let i = 0; i < creatureCount; i += 1) {
      const c = CREATURE_POOL[(i * 3 + s) % CREATURE_POOL.length];
      const t = i % 4 === 0;
      bf.push(perm(ctl, c[0], { power: c[2], toughness: c[3], tapped: t, damage: (s === 0 && i === 2) ? 2 : 0 }));
    }
    if (s === 0) {
      bf.push(perm(ctl, "Stonehide Colossus", { power: 5, toughness: 5, damage: 6 }));
      bf.push(perm(ctl, "Whispering Shade", { power: 2, toughness: 2, counters: [{ type: "+1/+1", count: 3 }] }));
      bf.push(perm(ctl, "Mana Locket"));
      bf.push(perm(ctl, "Mystic Ledger", { tapped: true }));
      bf.push(perm(ctl, "Ward of Embers"));
      bf.push(perm(ctl, "Mystery Morph", { face_down: true, power: 2, toughness: 2 }));
      // 30 identical tokens in three states: 12 ready, 10 tapped, 8 with a +1/+1 counter
      for (let i = 0; i < 12; i += 1) bf.push(perm(ctl, "Spirit Token", { power: 1, toughness: 1 }));
      for (let i = 0; i < 10; i += 1) bf.push(perm(ctl, "Spirit Token", { power: 1, toughness: 1, tapped: true }));
      for (let i = 0; i < 8; i += 1) bf.push(perm(ctl, "Spirit Token", { power: 2, toughness: 2, counters: [{ type: "+1/+1", count: 1 }] }));
    } else {
      bf.push(perm(ctl, "Mana Locket", { tapped: s % 2 === 0 }));
      if (s === 1) {
        bf.push(perm(ctl, "Skyreef Drake", { power: 2, toughness: 3, damage: 1 }));
        bf.push(perm(ctl, "Spirit Choir"));
      }
      if (s === 2 && seatCount >= 4) {
        // a stolen creature: controller is this seat, owner is seat 1 (frame carries owner_id: feature-detect demo)
        bf.push(perm(ctl, "Thornback Mauler", { power: 4, toughness: 4, owner_id: ids[1] }));
      }
    }
    players.push({
      player_id: ctl, seat: s, life: s === 0 ? 31 : [0, 19, 8, 0, 33, 12][s] || 25,
      has_lost: false, poison_counters: 0,
      hand_count: s === 0 ? 7 : 4 + Math.floor(rnd() * 4), library_count: 60 + Math.floor(rnd() * 25),
      battlefield: bf,
      graveyard: Array.from({ length: 3 + s }, (_, i) => ({ name: ["Burnout Bolt", "Moonlit Rite", "Verdant Surge", "Council of Embers"][i % 4], object_id: `gy-${s}-${i}` })),
      exile: [], command: [], mana_pool: undefined,
    });
  }
  // eliminated seat and poison
  const elim = seatCount === 6 ? 4 : 3;
  players[elim].has_lost = true; players[elim].life = -4; players[elim].battlefield = players[elim].battlefield.slice(0, 3);
  players[2].poison_counters = 4;
  if (seatCount === 6) players[5].poison_counters = 9;
  // own hand + command
  players[0].hand = ["Moonlit Rite", "Burnout Bolt", "Verdant Surge", "Council of Embers", "Lantern Sprite", "Mossy Glade", "Arcane Signet Replica"].map((n, i) => ({ name: n, object_id: `hand-${i}` }));
  for (let s = 0; s < seatCount; s += 1) {
    if (s !== elim) players[s].command = [{ name: COMMANDERS[s], object_id: `cmd-${s}` }];
  }
  const commander_status = [];
  for (let s = 0; s < seatCount; s += 1) {
    const dmg = [];
    commander_status.push({ owner_id: ids[s], name: COMMANDERS[s], casts_from_command: [1, 3, 0, 2, 0, 1][s], commander_damage_to_player: dmg });
  }
  // commander damage on two victims by seat 1's commander, plus one from seat 0's commander
  commander_status[1].commander_damage_to_player.push({ player_id: OWN_ID, total: 16 }, { player_id: ids[2], total: 7 });
  commander_status[0].commander_damage_to_player.push({ player_id: ids[1], total: 3 });
  if (seatCount === 6) commander_status[5].commander_damage_to_player.push({ player_id: OWN_ID, total: 9 }, { player_id: ids[4], total: 21 });
  // stack: 3 identical triggers from seat 1, then a spell from seat 2 on top
  const trig = `stack ability (Mire Tyrant: Whenever a creature dies, put a +1/+1 counter on it.)`;
  reg(trig, "Ability", "#222");
  const stack = [
    { name: "Burnout Bolt", object_id: "st-0", controller_id: ids[2], face_down: false },
    { name: trig, object_id: "st-1", controller_id: ids[1], face_down: false },
    { name: trig, object_id: "st-2", controller_id: ids[1], face_down: false },
    { name: trig, object_id: "st-3", controller_id: ids[1], face_down: false },
    { name: "Moonlit Rite", object_id: "st-4", controller_id: ids[0], face_down: false },
  ];
  const pilot_state = {
    active_player_id: ids[1], actor_id: OWN_ID, phase: "combat", step: "declare_blockers", seat: 0,
    turn_number: 23, players, commander_status, stack,
  };
  const header = {
    seats: Array.from({ length: seatCount }, (_, s) => ({ seat: s, deck_id: `deck-${s + 1}`, pilot: s === 0 ? "Mensch" : "Heuristic", commanders: [COMMANDERS[s]] })),
    human_seats: [0], seed, engine_commit: "synthetic", bridge_jar_sha256: "0".repeat(64), data_class: "PLAYED_GAME", started_at: "synthetic",
  };
  const pending_decision = {
    actor_id: OWN_ID, context: {}, decision_class: "priority", decision_id: `dec-${seatCount}`,
    legal_options: [{ label: "Pass priority", metadata: {}, option_id: "opt-pass", option_type: "pass_priority" }],
    maximum_selections: 1, minimum_selections: 1, prompt: "Choose priority action", seat: 0, pilot_state,
  };
  return { header, pending_decision, catalogue: CATALOGUE, seatCount };
}

module.exports = { build, CATALOGUE, OWN_ID };
