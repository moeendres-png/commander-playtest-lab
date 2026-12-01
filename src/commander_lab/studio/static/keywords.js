"use strict";
// Keyword reminder reference for the game page (#2030, Bold-UX N4).
//
// HONEST SCOPE: the sentences below are a hand-maintained, static English
// reference table, modelled on the Comprehensive Rules glossary formulations
// for each keyword. They are REMINDER TEXT — reading help next to the card,
// never engine data, never frame values, and they decide nothing: XMage stays
// the sole rules authority, this module only explains printed words. No local
// data source carries a keyword-to-reminder table (not the store, not the
// Scryfall snapshot — reminder text there is card-individual parenthetical
// text), so the table lives here, in one place, and feeds both surfaces that
// show it (tile badges and the card zoom), so the two can never drift apart.
//
// Coverage discipline: the evergreen set plus the most frequent named
// mechanics of the local corpus (store count over scryfall_card.keywords:
// Flying 3378, Enchant 1283, Trample 1069, Vigilance 788, Haste 710, Flash
// 647, Equip 640, Mill 621, Scry 454, Reach 453, Menace 432, First strike
// 418, Cycling 410, Lifelink 408, Deathtouch 367, Defender 317, Surveil 283,
// Kicker 238, Flashback 220, Ward 219, Protection 214, Partner 147,
// Proliferate 108, Convoke 106, Prowess 103 — plus Cascade, Toxic, Fight and
// Investigate, whose reminder sentences are fixed rule text). A keyword that
// is not in the table gets NO guessed sentence: its badge stays and the
// missing explanation stays visible. Parameter discipline: no sentence
// carries a concrete number or cost copied from any single card — Ward never
// names a cost, Scry/Surveil/Mill never name a count; the card itself shows
// its own values.
//
// Ability words (Landfall, Threshold, ...) are NOT keyword abilities: they
// carry no rules meaning of their own, so they get no sentence either — the
// table names them as ability words so the page can say exactly that instead
// of silently showing nothing.
//
// Display boundary: badges and the zoom list name a card's PRINTED keywords
// (the store's keywords column, served by /api/public-cards, or the keywords
// a live-frame card object already carries). Keywords GRANTED by other cards
// (equipment, anthems, ...) are not published by the frame — no attachments[]
// exists (bridge-schema audit #1933) — and are never claimed here. Face-down
// cards resolve to no keywords at all.

const StudioKeywords = (() => {
  // key: normalized keyword name (lowercase, single spaces) — the store's
  // Scryfall spelling ("First strike") is kept as the display name.
  const REMINDERS = {
    // ---- evergreen -------------------------------------------------------
    "flying": { name: "Flying", text: "Can only be blocked by creatures with flying or reach." },
    "reach": { name: "Reach", text: "Can block creatures with flying." },
    "vigilance": { name: "Vigilance", text: "Attacking doesn't cause this creature to tap." },
    "haste": { name: "Haste", text: "Can attack and use tap abilities as soon as it comes under your control." },
    "flash": { name: "Flash", text: "You may cast this spell any time you could cast an instant." },
    "defender": { name: "Defender", text: "This creature can't attack." },
    "first strike": { name: "First strike", text: "Deals combat damage before creatures without first strike." },
    "double strike": { name: "Double strike", text: "Deals both first-strike and regular combat damage." },
    "deathtouch": { name: "Deathtouch", text: "Any amount of damage this deals to a creature is enough to destroy that creature." },
    "lifelink": { name: "Lifelink", text: "Damage dealt by this also causes its controller to gain that much life." },
    "trample": { name: "Trample", text: "Can deal excess combat damage to the player or planeswalker it's attacking." },
    "menace": { name: "Menace", text: "Can't be blocked except by two or more creatures." },
    "indestructible": { name: "Indestructible", text: "Damage and effects that say 'destroy' don't destroy this permanent." },
    "hexproof": { name: "Hexproof", text: "Can't be the target of spells or abilities your opponents control." },
    "ward": { name: "Ward", text: "Whenever this becomes the target of a spell or ability an opponent controls, counter it unless that player pays the ward cost shown on the card." },
    "protection": { name: "Protection", text: "Can't be blocked, targeted, dealt damage, enchanted, or equipped by anything of the chosen quality." },
    // ---- frequent named mechanics of the corpus --------------------------
    "enchant": { name: "Enchant", text: "This Aura attaches to the permanent or player of the kind named after 'enchant'." },
    "equip": { name: "Equip", text: "Pay the equip cost to attach this Equipment to a creature you control; equip only as a sorcery." },
    "cycling": { name: "Cycling", text: "Pay the cycling cost and discard this card: draw a card." },
    "kicker": { name: "Kicker", text: "You may pay the kicker cost in addition to the spell's other costs; the spell then gets the extra effect stated on it." },
    "flashback": { name: "Flashback", text: "You may cast this card from your graveyard for its flashback cost; then exile it." },
    "partner": { name: "Partner", text: "You can have two commanders if both have partner." },
    "partner with": { name: "Partner with", text: "The two cards named by 'partner with' can be your two commanders together." },
    "convoke": { name: "Convoke", text: "Each creature you tap while casting this spell pays for one generic mana or one mana of that creature's color." },
    "prowess": { name: "Prowess", text: "Whenever you cast a noncreature spell, this creature gets +1/+1 until end of turn." },
    "cascade": { name: "Cascade", text: "When you cast this spell, exile cards from the top of your library until you exile a nonland card with a lesser mana value; you may cast it without paying its mana cost, then put the exiled cards on the bottom in a random order." },
    "toxic": { name: "Toxic", text: "Players dealt combat damage by this creature also get that many poison counters." },
    // ---- keyword actions with one fixed sentence --------------------------
    "scry": { name: "Scry", text: "Look at the top cards of your library; put any number of them on the bottom and the rest on top in any order." },
    "surveil": { name: "Surveil", text: "Look at the top cards of your library; put any number of them into your graveyard and the rest on top in any order." },
    "mill": { name: "Mill", text: "Put the top cards of a library into that player's graveyard." },
    "fight": { name: "Fight", text: "This creature deals damage equal to its power to another creature, and that creature deals damage equal to its power back to it." },
    "investigate": { name: "Investigate", text: "Create a Clue token: a colorless artifact token you can pay {2} and sacrifice to draw a card." },
    "proliferate": { name: "Proliferate", text: "Choose any number of permanents and/or players and give each another counter of each kind already there." },
  };

  // Ability words: labels that tie a card's own text together; they are not
  // abilities and get no sentence (see the header). Normalized names.
  const ABILITY_WORDS = new Set([
    "landfall", "metalcraft", "threshold", "delirium", "domain", "hellbent",
    "morbid", "ferocious", "formidable", "raid", "revolt", "coven",
    "magecraft", "battalion", "grandeur", "kinship", "chroma", "sweep",
    "radiance", "barrage", "tribute", "descend", "pack tactics",
    "join forces", "tempting offer", "fateful hour", "lieutenant",
    "will of the council", "council's dilemma",
  ]);

  // Short badge labels for the tile's lower edge; anything not listed keeps
  // its display name.
  const SHORT_LABELS = {
    "vigilance": "Vigil.",
    "defender": "Def.",
    "first strike": "F. strike",
    "double strike": "D. strike",
    "deathtouch": "D.touch",
    "lifelink": "Lifel.",
    "trample": "Tramp.",
    "indestructible": "Indest.",
    "hexproof": "Hexpr.",
    "protection": "Prot.",
    "flashback": "Flashb.",
    "partner with": "Partner+",
    "investigate": "Invest.",
    "proliferate": "Prolif.",
  };

  const MAX_TILE_BADGES = 3;
  const ABILITY_WORD_NOTE = "Ability word — it has no rules meaning of its own; the card text says what it does.";
  const NO_REMINDER_NOTE = "No reminder text in the reference table.";

  // The combat-preview fallback (extractKeywords in combat_preview_ux.js)
  // reports these booleans; the order here is the display order of the subset.
  const COMBAT_BOOLEAN_NAMES = [
    ["flying", "Flying"],
    ["reach", "Reach"],
    ["firstStrike", "First strike"],
    ["doubleStrike", "Double strike"],
    ["deathtouch", "Deathtouch"],
    ["lifelink", "Lifelink"],
    ["trample", "Trample"],
    ["menace", "Menace"],
    ["indestructible", "Indestructible"],
  ];

  function normalizeName(name) {
    return typeof name === "string" ? name.trim().replace(/\s+/g, " ").toLowerCase() : "";
  }

  function entryFor(name) {
    return REMINDERS[normalizeName(name)] || null;
  }

  function displayName(name) {
    const entry = entryFor(name);
    if (entry) return entry.name;
    return typeof name === "string" ? name.trim().replace(/\s+/g, " ") : "";
  }

  function reminderFor(name) {
    const entry = entryFor(name);
    return entry ? entry.text : null;
  }

  function isAbilityWord(name) {
    return ABILITY_WORDS.has(normalizeName(name));
  }

  function classify(name) {
    if (entryFor(name)) return "reminder";
    if (isAbilityWord(name)) return "ability-word";
    return "unknown";
  }

  // One explanation record per keyword name; both surfaces (tile badges and
  // the zoom list) render from these records, so their texts are identical
  // by construction. text is the reminder sentence, or null — for an ability
  // word and for a keyword outside the table, where the UI shows the honest
  // note instead of a guessed sentence.
  function explain(name) {
    const entry = entryFor(name);
    return {
      name: displayName(name),
      kind: entry ? "reminder" : (isAbilityWord(name) ? "ability-word" : "unknown"),
      text: entry ? entry.text : null,
    };
  }

  function shortLabel(name) {
    return SHORT_LABELS[normalizeName(name)] || displayName(name);
  }

  function cleanNames(list) {
    if (!Array.isArray(list)) return [];
    const seen = new Set();
    const out = [];
    for (const item of list) {
      if (typeof item !== "string") continue;
      const name = item.trim().replace(/\s+/g, " ");
      if (!name) continue;
      const key = name.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(name);
    }
    return out;
  }

  function namesFromCombatBooleans(booleans) {
    if (!booleans || typeof booleans !== "object") return [];
    return COMBAT_BOOLEAN_NAMES.filter(([key]) => booleans[key] === true).map(([, name]) => name);
  }

  // The printed keywords of one card, from the sources the page already has,
  // in the precedence of enrichCard (combat_preview_ux.js): keywords a card
  // object itself carries (live-frame pilot-state cards) first, then the
  // public facts (the store's keywords column via /api/public-cards), then —
  // only when neither carries any — the combat-preview text extraction, an
  // honest subset of nine combat keywords read off the oracle text.
  // Face-down cards resolve to nothing: their printed side is not public.
  function resolveKeywords(input) {
    const { card, fact, combatBooleans } = input || {};
    if (card && card.face_down === true) return [];
    const fromCard = cleanNames(card ? card.keywords : null);
    if (fromCard.length) return fromCard;
    const fromFact = cleanNames(fact ? fact.keywords : null);
    if (fromFact.length) return fromFact;
    return namesFromCombatBooleans(combatBooleans);
  }

  // Tile model: at most MAX_TILE_BADGES badges on the lower edge, the rest
  // counted as overflow ("+N" — the zoom lists all of them).
  function badgeModel(names, maxVisible) {
    const list = cleanNames(names);
    const limit = Number.isInteger(maxVisible) && maxVisible > 0 ? maxVisible : MAX_TILE_BADGES;
    const visible = list.slice(0, limit).map((name) => Object.assign(explain(name), { short: shortLabel(name) }));
    return { visible, overflow: Math.max(0, list.length - visible.length), total: list.length };
  }

  // Zoom model: every resolved keyword with its explanation record.
  function zoomModel(names) {
    return cleanNames(names).map((name) => explain(name));
  }

  return {
    MAX_TILE_BADGES,
    ABILITY_WORD_NOTE,
    NO_REMINDER_NOTE,
    REMINDER_NAMES: Object.values(REMINDERS).map((entry) => entry.name),
    ABILITY_WORD_NAMES: [...ABILITY_WORDS],
    normalizeName,
    displayName,
    reminderFor,
    isAbilityWord,
    classify,
    explain,
    shortLabel,
    cleanNames,
    namesFromCombatBooleans,
    resolveKeywords,
    badgeModel,
    zoomModel,
  };
})();
if (typeof globalThis !== "undefined") globalThis.StudioKeywords = StudioKeywords;
if (typeof module !== "undefined") module.exports = StudioKeywords;
