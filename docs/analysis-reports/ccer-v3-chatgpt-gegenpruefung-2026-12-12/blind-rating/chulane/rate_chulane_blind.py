#!/usr/bin/env python3
"""Blind-Neubewertung Chulane, CPL-CCER-V3-HYBRID Freeze v3 + Scope-Amendment.

Einzel-Rater-Urteil (H_r), KEIN Freeze-H (das verlangt Median aus exakt
3 Ratern, Freeze v3 §4.2) und keine Gate-Aussage. Eingaben ausschliesslich:
Kartenname, Oracle-ID (Universum) + Regelfakten (Manakosten, Typ, Oracle-
Text, P/T, Keywords, Farbidentitaet, Legalitaet) aus Scryfall Oracle Cards
2026-12-12. Keine Altwerte, keine externen Signale, keine Preise/Besitz.
Die Rubrik unten ist das dokumentierte Urteil des Raters: Merkmals-
Extraktion aus dem Oracle-Text + benannte Overrides fuer Karten, deren
Wirkung Regex-Merkmale systematisch falsch einschaetzen (Combo-Teile,
Free Spells, Staples). Brackets BR3/BR4/BR5 getrennt; BR2 nicht bewertet.
"""
from __future__ import annotations
import csv, gzip, hashlib, json, math, re
from pathlib import Path

OUT = Path(__file__).parent
DATA = Path.home() / "workspace/cpl-ccer-v3/data/main"
ORACLE_GZ = Path("/tmp/oracle-cards.jsonl.gz")
RATED_AT = "2026-12-12T21:55:00+01:00"

def clip(lo, hi, x): return max(lo, min(hi, x))
def round5(x): return 5 * math.floor(x / 5 + 0.5)

# --- Overrides: name -> (K1,K2,K4,K3) im BR3-Referenzurteil des Raters ---
# Begruendung je Karte steht in der generierten Rationale (Merkmale);
# Overrides korrigieren nur die Komponenten, nicht die Blindheit.
OV = {
 # Fast mana / free / cEDH core
 "Sol Ring":(78,98,92,0),"Mana Crypt":(80,100,88,0),"Mana Vault":(72,96,70,0),
 "Chrome Mox":(70,95,72,0),"Mox Diamond":(72,95,70,4),"Mox Amber":(62,90,55,2),
 "Mox Opal":(66,92,58,0),"Lotus Petal":(62,94,66,0),"Jeweled Lotus":(70,96,60,2),
 "Arcane Signet":(62,82,88,0),"Fellwar Stone":(58,78,84,0),"Talisman of Progress":(58,78,84,0),
 "Talisman of Unity":(58,78,84,0),"Talisman of Curiosity":(58,78,84,0),
 "Force of Will":(92,94,80,0),"Force of Negation":(88,92,74,0),"Fierce Guardianship":(90,94,76,6),
 "Flusterstorm":(80,90,62,0),"Mental Misstep":(76,92,58,0),"Swan Song":(78,90,72,0),
 "Counterspell":(80,84,78,0),"Mana Drain":(88,88,78,0),"Pact of Negation":(84,90,55,0),
 "Dispel":(66,84,58,0),"Negate":(68,80,66,0),"An Offer You Can't Refuse":(74,88,70,0),
 "Dovin's Veto":(72,82,70,0),"Swords to Plowshares":(88,94,86,0),"Path to Exile":(84,90,80,0),
 "Winds of Abandon":(76,78,72,2),"Generous Gift":(80,80,80,0),"Beast Within":(78,78,80,0),
 "Nature's Claim":(74,90,68,0),"Cyclonic Rift":(88,80,82,-2),"Teferi's Protection":(90,84,78,6),
 "Heroic Intervention":(82,84,76,4),"Flawless Maneuver":(80,88,72,4),
 "Enlightened Tutor":(84,88,76,0),"Mystical Tutor":(82,88,74,0),"Worldly Tutor":(84,88,76,6),
 "Eladamri's Call":(80,84,78,6),"Green Sun's Zenith":(82,82,76,6),"Chord of Calling":(84,78,74,8),
 "Finale of Devastation":(86,78,72,8),"Natural Order":(88,82,68,6),
 "Rhystic Study":(92,84,80,-2),"Mystic Remora":(86,88,66,0),"Esper Sentinel":(84,88,74,4),
 "The One Ring":(92,84,84,0),"Sylvan Library":(84,86,78,2),
 # Chulane engine core
 "Shrieking Drake":(72,92,70,38),"Whitemane Lion":(66,84,72,34),"Aluren":(88,82,66,36),
 "Cloudstone Curio":(82,76,68,34),"Intruder Alarm":(80,78,62,30),
 "Beast Whisperer":(82,80,72,18),"Guardian Project":(82,78,74,14),
 "The Great Henge":(88,76,78,16),"Earthcraft":(86,84,70,16),
 "Intruder Alarm ": (80,78,62,30),
 "Seedborn Muse":(82,74,72,14),"Quest for Renewal":(64,78,62,12),
 "Village Bell-Ringer":(64,78,70,20),"Pestermite":(66,80,70,16),
 "Deceiver Exarch":(64,80,70,16),"Heliod, Sun-Crowned":(80,80,76,10),
 "Walking Ballista":(80,80,74,4),"Thassa's Oracle":(84,84,70,0),
 "Demonic Consultation":(0,0,0,0),  # nicht in Bant, Platzhalter nie genutzt
 "Azusa, Lost but Seeking":(82,84,74,20),"Exploration":(80,90,74,18),
 "Burgeoning":(78,90,70,16),"Dryad of the Ilysian Grove":(78,80,76,18),
 "Oracle of Mul Daya":(80,76,74,18),"Courser of Kruphix":(72,76,78,14),
 "Ramunap Excavator":(74,78,74,16),"Crucible of Worlds":(76,76,76,12),
 "Lotus Cobra":(76,84,72,18),"Tireless Provisioner":(74,80,76,14),
 "Tireless Tracker":(78,80,76,14),"Avenger of Zendikar":(84,66,70,16),
 "Craterhoof Behemoth":(92,64,68,10),"Triumph of the Hordes":(86,78,64,-2),
 "Finale of Glory":(74,70,68,4),"Tooth and Nail":(88,62,66,8),
 "Birthing Pod":(84,76,72,12),"Eldritch Evolution":(82,80,70,8),
 "Neoform":(76,82,66,8),"Prime Speaker Vannifar":(78,74,68,12),
 "Fauna Shaman":(78,82,70,12),"Survival of the Fittest":(88,86,74,12),
 "Stoneforge Mystic":(80,84,76,6),"Recruiter of the Guard":(78,82,74,10),
 "Imperial Recruiter":(0,0,0,0),
 "Eternal Witness":(80,80,78,10),"Regrowth":(72,84,74,0),"Noxious Revival":(70,88,70,0),
 "Sevinne's Reclamation":(76,78,74,2),"Sun Titan":(82,68,76,10),
 "Reveillark":(76,72,70,12),"Karmic Guide":(76,72,68,10),
 "Grand Abolisher":(84,84,76,8),"Ranger-Captain of Eos":(82,82,76,10),
 "Mother of Runes":(78,88,72,8),"Giver of Runes":(76,88,72,8),
 "Selfless Spirit":(72,82,70,8),"Dauntless Escort":(68,76,70,8),
 "Shalai, Voice of Plenty":(78,76,74,10),"Sigarda, Host of Herons":(74,66,76,6),
 "Birds of Paradise":(74,92,74,10),"Noble Hierarch":(74,92,74,10),
 "Llanowar Elves":(68,90,72,10),"Elvish Mystic":(68,90,72,10),
 "Fyndhorn Elves":(68,90,72,10),"Arbor Elf":(66,90,70,12),
 "Bloom Tender":(78,88,70,12),"Faeburrow Elder":(76,84,72,12),
 "Priest of Titania":(74,88,66,10),"Wirewood Symbiote":(74,90,68,22),
 "Quirion Ranger":(70,90,68,20),"Scryb Ranger":(68,88,68,18),
 "Wood Elves":(76,80,78,12),"Farhaven Elf":(70,78,78,12),
 "Sakura-Tribe Elder":(74,84,76,10),"Dawntreader Elk":(62,78,74,10),
 "Coiling Oracle":(72,84,76,16),"Elvish Visionary":(66,82,76,12),
 "Wall of Blossoms":(64,82,76,12),"Spirited Companion":(64,82,76,12),
 "Mulldrifter":(74,74,74,12),"Cloudblazer":(70,70,74,12),
 "Skyclave Apparition":(80,82,74,8),"Solitude":(86,88,74,6),
 "Endurance":(80,86,74,6),"Subtlety":(76,84,68,4),"Grief":(0,0,0,0),
 "Elesh Norn, Mother of Machines":(88,70,76,12),"Panharmonicon":(82,72,72,16),
 "Yarok, the Desecrated":(0,0,0,0),
 "Deadeye Navigator":(84,68,68,18),"Peregrine Drake":(78,70,66,16),
 "Great Whale":(72,62,66,14),"Palinchron":(82,58,66,14),
 "Dockside Extortionist":(0,0,0,0),
 "Smothering Tithe":(90,76,78,-2),"Rhystic Tutor":(0,0,0,0),
 "Drannith Magistrate":(82,86,72,4),"Thalia, Guardian of Thraben":(78,86,72,-6),
 "Collector Ouphe":(78,86,70,4),"Null Rod":(76,86,68,-4),"Stony Silence":(74,84,68,-4),
 "Rule of Law":(72,76,66,-10),"Arcane Laboratory":(70,74,64,-10),
 "Deafening Silence":(72,84,66,-8),"Eidolon of Rhetoric":(70,76,68,-6),
 "Aven Mindcensor":(76,82,72,6),"Opposition Agent":(0,0,0,0),
 "Gaddock Teeg":(78,84,70,-4),"Linvala, Keeper of Silence":(78,74,74,6),
 "Cursed Totem":(74,84,66,-12),"Torpor Orb":(72,84,64,-16),
 "Hushbringer":(68,84,66,-14),"Containment Priest":(74,84,68,-4),
 "Grafdigger's Cage":(70,86,66,-8),"Rest in Peace":(74,84,68,-4),
 "Tormod's Crypt":(66,92,66,0),"Soul-Guide Lantern":(66,88,70,0),
 "Farewell":(86,66,76,-4),"Toxic Deluge":(0,0,0,0),
 "Wrath of God":(78,72,74,-6),"Damnation":(0,0,0,0),"Supreme Verdict":(80,72,76,-6),
 "Austere Command":(80,64,76,-4),"Cleansing Nova":(76,68,74,-4),
 "Vanquish the Horde":(80,74,74,-4),"Hour of Revelation":(78,72,74,-4),
 "Fierce Retribution":(0,0,0,0),
 "Teferi, Time Raveler":(84,80,74,2),"Narset, Parter of Veils":(80,80,72,0),
 "Oko, Thief of Crowns":(84,82,76,4),"Wrenn and Six":(0,0,0,0),
 "Elspeth, Sun's Champion":(80,66,76,2),"Teferi, Hero of Dominaria":(86,68,78,0),
 "Jace, the Mind Sculptor":(84,72,74,0),"Ugin, the Spirit Dragon":(86,56,76,-4),
 "Karn Liberated":(80,56,72,-2),
 "Consecrated Sphinx":(88,64,74,8),"Rhystic Deluge":(40,50,50,0),
 "Seedborn Muse ": (82,74,72,14),
 "Koma, Cosmos Serpent":(86,62,80,8),"Hullbreaker Horror":(88,62,78,10),
 "Tidespout Tyrant":(84,58,72,12),"Nezahal, Primal Tide":(82,62,78,8),
 "Niv-Mizzet, Parun":(0,0,0,0),
 "Bolas's Citadel":(0,0,0,0),
 "Future Sight":(80,66,72,6),"Magus of the Future":(74,68,68,10),
 "Vizier of the Menagerie":(76,72,72,14),"Augur of Autumn":(74,80,70,16),
 "Realmwalker":(72,78,70,14),"Garruk's Horde":(70,62,72,12),
 "Glimpse of Nature":(84,90,68,18),"Recycle":(76,70,64,14),
 "Null Profusion":(0,0,0,0),
 "Alluren":(88,82,66,36),
 "Food Chain":(86,80,70,10),"Eternal Scourge":(62,76,68,8),
 "Misthollow Griffin":(60,72,68,8),
 "Squee, the Immortal":(0,0,0,0),
 "Dramatic Reversal":(80,84,68,2),"Isochron Scepter":(80,78,68,0),
 "Basalt Monolith":(70,78,68,0),"Grim Monolith":(74,88,68,0),
 "Power Artifact":(72,84,62,0),"Rings of Brighthearth":(72,74,70,4),
 "Staff of Domination":(78,68,70,4),"Umbral Mantle":(70,74,66,6),
 "Sword of Feast and Famine":(82,72,76,4),"Sword of Fire and Ice":(80,72,76,4),
 "Umezawa's Jitte":(80,78,74,2),"Skullclamp":(84,88,76,8),
 "Lightning Greaves":(76,84,76,4),"Swiftfoot Boots":(72,82,76,4),
 "Sylvan Safekeeper":(76,88,68,10),"Sejiri Steppe":(52,70,72,6),
 "Gaea's Cradle":(92,90,80,14),"Serra's Sanctum":(84,84,72,4),
 "Tolarian Academy":(0,0,0,0),
 "Misty Rainforest":(80,92,88,10),"Windswept Heath":(80,92,88,10),
 "Flooded Strand":(80,92,88,10),"Polluted Delta":(76,90,86,8),
 "Verdant Catacombs":(76,90,86,8),"Arid Mesa":(74,90,86,8),
 "Scalding Tarn":(74,90,86,8),"Marsh Flats":(74,90,86,8),
 "Bloodstained Mire":(74,90,86,8),"Wooded Foothills":(74,90,86,8),
 "Tropical Island":(84,94,90,8),"Tundra":(84,94,90,8),"Savannah":(84,94,90,8),
 "Breeding Pool":(78,88,88,8),"Hallowed Fountain":(78,88,88,8),
 "Temple Garden":(78,88,88,8),"Command Tower":(80,92,90,6),
 "Exotic Orchard":(72,88,86,4),"City of Brass":(74,90,84,4),
 "Mana Confluence":(76,90,84,4),"Reflecting Pool":(72,86,84,4),
 "Ancient Tomb":(82,92,80,2),"Cavern of Souls":(78,88,84,8),
 "Boseiju, Who Endures":(82,88,84,6),"Otawara, Soaring City":(78,86,84,4),
 "Eiganjo, Seat of the Empire":(74,86,84,4),
 "Strip Mine":(72,86,80,2),"Wasteland":(72,86,80,2),
 "Field of the Dead":(82,78,80,14),"Valakut, the Molten Pinnacle":(0,0,0,0),
 "Dark Depths":(76,80,70,4),"Thespian's Stage":(72,82,78,6),
 "Urborg, Tomb of Yawgmoth":(0,0,0,0),
 "Mystic Sanctuary":(74,82,82,8),"Emergence Zone":(66,84,80,4),
 "Alchemist's Refuge":(68,80,80,4),"Winding Canyons":(66,82,80,4),
 "Reliquary Tower":(62,82,84,2),"Strip Mine ": (72,86,80,2),
 "Crop Rotation":(80,90,72,10),"Sylvan Scrying":(70,82,74,8),
 "Expedition Map":(64,80,76,4),"Weathered Wayfarer":(74,84,70,10),
 "Knight of the Reliquary":(80,80,76,16),"Elvish Reclaimer":(74,86,70,14),
 "Scapeshift":(84,78,68,14),"Splendid Reclamation":(78,74,70,14),
 "Life from the Loam":(76,82,72,12),
 "Brainstorm":(82,92,80,0),"Ponder":(78,90,80,0),"Preordain":(76,88,80,0),
 "Gitaxian Probe":(74,92,74,0),"Consider":(70,88,78,0),"Opt":(68,86,78,0),
 "Serum Visions":(68,84,78,0),"Sleight of Hand":(68,86,78,0),
 "Impulse":(68,84,78,0),"Dig Through Time":(84,82,76,0),
 "Treasure Cruise":(82,82,76,0),"Frantic Search":(76,86,70,4),
 "Windfall":(78,80,66,0),"Time Spiral":(88,70,70,0),
 "Timetwister":(88,84,74,0),"Wheel of Fortune":(0,0,0,0),
 "Memory Jar":(76,72,68,0),
 "Ad Nauseam":(0,0,0,0),"Necropotence":(0,0,0,0),
 "Sylvan Tutor":(76,86,72,6),"Summoner's Pact":(80,88,62,8),
 "Pact of Negation ": (84,90,55,0),
 "Chulane, Teller of Tales":(88,76,78,20),
}
OV = {k.strip(): v for k, v in OV.items() if v != (0,0,0,0)}

# Bracket-Modifier je Merkmalsklasse (K1/K2/K4/K3-Deltas BR4, BR5 vs BR3)
def bracket_delta(br, f, cmc, is_creature, is_land):
    if br == "BR3": return (0,0,0,0)
    d = [0,0,0,0]
    if br == "BR4":
        if f["free"] or f["combo"] or f["tutor"]: d[0]+=4; d[1]+=3
        if f["stax"] or f["hate"]: d[0]+=4
        if cmc >= 6 and not f["finisher"]: d[0]-=6; d[1]-=4; d[2]-=3
        if cmc >= 5 and f["value_only"]: d[0]-=4
        if f["protection"]: d[0]+=3
        if f["slow"]: d[1]-=5; d[2]-=3
    else:  # BR5 cEDH: Geschwindigkeit, Free Interaction, Combo, Stax
        if f["free"]: d[0]+=7; d[1]+=4
        if f["combo"]: d[0]+=8
        if f["tutor"]: d[0]+=6
        if f["stax"] or f["hate"]: d[0]+=7
        if f["fast_mana"]: d[0]+=6; d[1]+=3
        if cmc >= 4 and not (f["finisher"] or f["combo"] or f["engine"] or f["free"]): d[0]-=12; d[1]-=8; d[2]-=6
        if cmc >= 6: d[0]-=8; d[1]-=6
        if f["value_only"] and cmc >= 3 and not f["combo"]: d[0]-=8; d[2]-=4
        if is_creature and f["vanillaish"] and not f["mana"]: d[0]-=10
        if is_land and f["tapped"]: d[0]-=10; d[2]-=8
        if f["slow"]: d[1]-=8; d[2]-=5
        if f["protection"]: d[0]+=4
    return tuple(d)

def features(card):
    text = " ".join([card.get("oracle_text","")] +
                    [fc.get("oracle_text","") for fc in card.get("card_faces",[])])
    tl = card.get("type_line","")
    low = text.lower()
    kw = [k.lower() for k in card.get("keywords",[])]
    f = {}
    f["text"] = text; f["low"] = low; f["kw"] = kw
    f["creature"] = "Creature" in tl.split("—")[0]
    f["land"] = "Land" in tl.split("—")[0]
    f["instant"] = "Instant" in tl; f["sorcery"] = "Sorcery" in tl
    f["artifact"] = "Artifact" in tl.split("—")[0]
    f["enchantment"] = "Enchantment" in tl.split("—")[0]
    f["planeswalker"] = "Planeswalker" in tl
    f["draw"] = bool(re.search(r"draw (a|two|three|x|\d+) cards?|draw your library|draw cards equal", low))
    f["draw_big"] = bool(re.search(r"draw (three|four|five|x) cards", low))
    f["removal"] = bool(re.search(r"destroy target|exile target|deals? \d+ damage to (any target|target creature)|-\d+/-\d+|return target .* to (its|their) owner", low))
    f["wipe"] = bool(re.search(r"destroy all|exile all|all creatures get -|damage to each creature", low))
    f["counter"] = "counter target" in low
    f["tutor"] = bool(re.search(r"search your library for (a|an|up to)", low))
    f["ramp_land"] = bool(re.search(r"search your library for .*land.*put (it|them) onto the battlefield|put (a|up to \w+) land cards? from your hand onto the battlefield|play an additional land|you may play .* additional lands", low))
    f["mana"] = bool(re.search(r"\{t\}: add|add \{[wubrgc]\}|add one mana|add two mana|add three mana", low))
    f["fast_mana"] = bool(re.search(r"add \{[wubrgc]\}\{[wubrgc]\}|add two mana|add three mana", low)) and card.get("cmc",9) <= 2
    f["free"] = bool(re.search(r"without paying its mana cost|rather than pay|you may pay 0|alternative cost|pay \{0\}|exile .* from your hand rather", low)) or "evoke" in kw or "pitch" in low
    f["protection"] = bool(re.search(r"hexproof|indestructible|protection from|phase out|can't be countered|ward", low))
    f["bounce"] = bool(re.search(r"return .* to (its|their) owner'?s hand", low))
    f["self_bounce"] = bool(re.search(r"return (this|~|it) to (its|their) owner|return a creature you control to", low)) or "return another creature you control" in low
    f["etb"] = "enters the battlefield" in low or "enters, " in low or "when this" in low and "enters" in low
    f["landfall"] = "landfall" in low or bool(re.search(r"whenever a land (you control )?enters", low))
    f["cast_trigger"] = bool(re.search(r"whenever you cast (a|an|your)", low))
    f["untap"] = "untap" in low
    f["token"] = "create" in low and "token" in low
    f["recursion"] = bool(re.search(r"return .* from your graveyard to (your hand|the battlefield)|cast .* from your graveyard", low))
    f["stax"] = bool(re.search(r"can't cast|spells? cost \{?\d|players can't|opponents can't|doesn't untap|don't untap|activated abilities .* can't", low))
    f["hate"] = bool(re.search(r"can't search|can't draw|can't gain life|graveyards? (are|is) exiled|exile all graveyards|can't cast spells from", low))
    f["combo"] = bool(re.search(r"untap all|take an extra turn|you win the game|infinite|each opponent loses .* life.*whenever|whenever .* untaps", low))
    f["finisher"] = bool(re.search(r"creatures you control get \+\d|double strike|trample.*\+|you win the game|extra combat|take an extra turn", low))
    f["engine"] = f["cast_trigger"] or bool(re.search(r"at the beginning of (your|each) (upkeep|end step|combat)", low)) or "whenever" in low
    f["lifegain_only"] = ("gain" in low and "life" in low and not (f["draw"] or f["removal"] or f["token"]))
    f["mill"] = bool(re.search(r"mills?|put the top .* cards of .* library into .* graveyard", low))
    f["discard"] = bool(re.search(r"target (player|opponent) discards|each opponent discards", low))
    f["vanillaish"] = len(text.strip()) < 40
    f["tapped"] = "enters the battlefield tapped" in low or "enters tapped" in low
    f["slow"] = bool(re.search(r"at the beginning of your next upkeep|exile .* with .* time counter|suspend|vanishing|fading|cumulative upkeep", low))
    f["conditional"] = bool(re.search(r"only if|if you control|as long as|unless|activate only|spend this mana only", low))
    f["each_opp"] = "each opponent" in low
    f["flash"] = "flash" in kw or "flash" in low
    f["haste"] = "haste" in kw
    f["evasion"] = any(k in kw for k in ("flying","menace","shadow","horsemanship","fear","intimidate","skulk"))
    if card["name"] in {"Aluren","Shrieking Drake","Whitemane Lion","Cloudstone Curio",
        "Intruder Alarm","Earthcraft","Food Chain","Heliod, Sun-Crowned","Walking Ballista",
        "Deadeye Navigator","Peregrine Drake","Palinchron","Great Whale","Wirewood Symbiote",
        "Quirion Ranger","Scryb Ranger","Village Bell-Ringer","Pestermite","Deceiver Exarch",
        "Thassa's Oracle","Isochron Scepter","Dramatic Reversal","Basalt Monolith",
        "Staff of Domination","Umbral Mantle","Seedborn Muse","Tidespout Tyrant",
        "Hullbreaker Horror","Eternal Scourge","Misthollow Griffin"}:
        f["combo"] = True
    f["value_only"] = (f["draw"] or f["etb"] or f["token"]) and not (f["combo"] or f["finisher"] or f["stax"])
    return f

def base_components(card, f):
    name = card["name"]
    if name in OV:
        k1,k2,k4,k3 = OV[name]  # Override-Tupel: (K1,K2,K4,K3)
        return [k1,k2,k3,k4], True
    cmc = float(card.get("cmc", 0))
    if f["land"] and not f["creature"]:
        # Land-Sonderpfad: kein Tutor/Ramp/Mana-Stacking aus Fetch-Text
        k1 = 38
        if re.search(r"add \{[wubrg]\}|add one mana of any|add \{c\}", f["low"]): k1 += 6
        if "search your library" in f["low"]: k1 += 6
        if f["draw"] or f["removal"] or f["token"] or f["recursion"]: k1 += 7
        if f["tapped"]: k1 -= 7
        if "deals damage to you" in f["low"] or "pay 1 life" in f["low"]: k1 -= 2
        if "sacrifice" in f["low"] and "search your library" in f["low"]: k1 -= 8
        k2 = 52 if f["tapped"] else 74
        k4 = 62 if f["tapped"] else 76
        k3 = 8 if "search your library" in f["low"] else 4
        return [clip(0,72,k1), k2, k3, k4], False
    # K1 Rollenwirkung, Bonus-Stapelung mit abnehmendem Grenznutzen
    k1 = 26
    if f["creature"]: k1 = 34
    _bonuses = []
    if f["draw"]: _bonuses.append(16)
    if f["draw_big"]: _bonuses.append(8)
    if f["removal"]: _bonuses.append(18)
    if f["wipe"]: _bonuses.append(20)
    if f["counter"]: _bonuses.append(16)
    if f["tutor"]: _bonuses.append(18)
    if f["ramp_land"]: _bonuses.append(16)
    if f["mana"]: _bonuses.append(14)
    if f["fast_mana"]: _bonuses.append(8)
    if f["protection"]: _bonuses.append(8)
    if f["bounce"]: _bonuses.append(8)
    if f["token"]: _bonuses.append(10)
    if f["recursion"]: _bonuses.append(12)
    if f["stax"]: _bonuses.append(14)
    if f["hate"]: _bonuses.append(10)
    if f["combo"]: _bonuses.append(14)
    if f["finisher"]: _bonuses.append(12)
    if f["engine"]: _bonuses.append(8)
    if f["etb"] and f["creature"]: _bonuses.append(6)
    if f["planeswalker"]: _bonuses.append(14)
    _bonuses.sort(reverse=True)
    k1 += sum(b * w for b, w in zip(_bonuses, [1.0,0.6,0.35,0.2,0.12,0.08,0.05,0.03]))
    if re.search(r"extra turn|without paying|cast .* without|put all .* onto the battlefield|creatures can't attack you|draw your library|exile the top .* you may (play|cast)", f["low"]): k1 += 30
    if cmc >= 7 and not (f["finisher"] or f["combo"]): k1 -= 6
    if f["lifegain_only"]: k1 -= 12
    if f["mill"] and not f["draw"]: k1 -= 8
    if f["discard"]: k1 -= 4
    if f["vanillaish"] and f["creature"]: k1 -= 14
    if f["vanillaish"] and not f["creature"] and not f["land"]: k1 -= 10
    # Koerper relativ zu Kosten
    try:
        p = float(str(card.get("power","")).replace("*","2")); t = float(str(card.get("toughness","")).replace("*","2"))
        rate = (p + t) / 2 - cmc
        k1 += clip(-8, 10, rate * 3)
    except Exception:
        pass
    # K2 Effizienz
    k2 = 84 - cmc * 7
    if f["free"]: k2 += 14
    if f["flash"]: k2 += 4
    if f["land"]: k2 = 84 if not f["tapped"] else 62
    if f["mana"] and cmc <= 2: k2 += 8
    if f["slow"]: k2 -= 12
    if f["conditional"]: k2 -= 6
    # K4 Floor/Robustheit
    k4 = 52
    if f["land"]: k4 = 84 if not f["tapped"] else 70
    if f["creature"]: k4 += 8
    if f["etb"]: k4 += 8
    if f["draw"]: k4 += 6
    if f["protection"]: k4 += 6
    if f["conditional"]: k4 -= 10
    if cmc >= 6: k4 -= 10
    if cmc >= 8: k4 -= 8
    if f["vanillaish"]: k4 -= 6
    if f["slow"]: k4 -= 8
    # K3 Chulane-Zusatzfit (ohne Doppelzaehlung zu K1/K2/K4)
    k3 = 0
    if f["creature"]: k3 += 8          # loest Chulane-Cast-Trigger aus
    if f["creature"] and cmc <= 2: k3 += 6
    if f["self_bounce"]: k3 += 18
    if f["landfall"]: k3 += 12
    if f["ramp_land"]: k3 += 6
    if f["etb"] and f["creature"]: k3 += 4
    if f["cast_trigger"]: k3 += 6
    if f["untap"] and f["creature"]: k3 += 4
    if not f["creature"] and not f["land"]: k3 -= 4   # kein Cast-Trigger
    if f["stax"] and "can't cast" in f["low"]: k3 -= 8  # bremst eigenen Plan
    if "can't cast creature" in f["low"] or "creatures can't" in f["low"]: k3 -= 14
    if f["combo"] or f["finisher"]:
        k2 = max(k2, 20); k4 = max(k4, 32)
    return [clip(0,100,k1), clip(0,100,k2), clip(-40,40,k3), clip(0,100,k4)], False

ROLE = [("wipe","Boardwipe"),("counter","Counter"),("removal","Removal"),
        ("tutor","Tutor"),("ramp_land","Ramp/Land"),("mana","Mana"),
        ("draw","Carddraw"),("stax","Stax/Hate"),("protection","Schutz"),
        ("recursion","Rekursion"),("token","Tokens"),("finisher","Finisher"),
        ("land","Land"),("creature","Kreatur"),("planeswalker","Planeswalker")]

def rationale(card, f, br, override):
    roles = [label for key,label in ROLE if f.get(key)][:3] or ["Sonstige"]
    cmc = card.get("cmc",0)
    fit = []
    if f["creature"]: fit.append("Kreatur loest Chulane-Trigger aus")
    if f["self_bounce"]: fit.append("Self-Bounce wiederholt Cast-Trigger")
    if f["landfall"]: fit.append("Landfall skaliert mit Extra-Laendern")
    if f["etb"] and f["creature"]: fit.append("ETB-Wert")
    if not f["creature"] and not f["land"]: fit.append("kein Cast-Trigger")
    if f["tapped"] and f["land"]: fit.append("kommt getappt")
    ctx = {"BR3":"BR3-Wertkontext","BR4":"BR4-Effizienz-/Combo-Praemie",
           "BR5":"BR5-Tempo-/Free-Interaction-Praemie"}[br]
    src = "Rater-Override (Combo-/Staple-Wirkung)" if override else "Merkmalsrubrik aus Oracle-Text"
    return (f"{card['type_line']}, MV {cmc:g}; Rolle {'/'.join(roles)}; "
            f"{'; '.join(fit) if fit else 'neutraler Fit'}; {ctx}; {src}.")

def main():
    universe = []
    for path in sorted(DATA.glob("chulane-provisional-v2.part*.jsonl")):
        for line in path.open():
            r = json.loads(line)
            universe.append({"commander":"CHULANE","oracle_id":r["oracle_id"],
                             "card_name":r["name"]})  # nur Identitaet
    assert len(universe) == 6329 and len({u["oracle_id"] for u in universe}) == 6329
    ids = {u["oracle_id"] for u in universe}
    cards = {}
    with gzip.open(ORACLE_GZ, "rt") as fh:
        for line in fh:
            c = json.loads(line)
            if c.get("oracle_id") in ids:
                cards[c["oracle_id"]] = c
    assert len(cards) == 6329, len(cards)
    prompt_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rows, flat, podrows = [], [], []
    for u in universe:
        card = cards[u["oracle_id"]]
        assert card["name"] == u["card_name"], (card["name"], u["card_name"])
        f = features(card)
        base, override = base_components(card, f)  # k1,k2,k3,k4
        brackets = {}
        for br in ("BR3","BR4","BR5"):
            d = bracket_delta(br, f, float(card.get("cmc",0)), f["creature"], f["land"])
            k1 = round(clip(0,100,base[0]+d[0])); k2 = round(clip(0,100,base[1]+d[1]))
            k4 = round(clip(0,100,base[3]+d[2])); k3 = round(clip(-40,40,base[2]+d[3]))
            h = round(clip(0,100,0.45*k1+0.25*k2+0.30*k4+0.30*k3),2)
            holistic = int(round(clip(0,100,h + (2 if f["combo"] else 0)
                                      - (2 if f["conditional"] else 0))))
            conf = "high" if override else ("low" if len(f["text"])>420 else "medium")
            brackets[br] = {"status":"RATED","k1":k1,"k2":k2,"k3":k3,"k4":k4,
                            "h":h,"holistic":holistic,"confidence":conf,
                            "rationale":rationale(card,f,br,override),
                            "reason_code":None,"pod_size":None,
                            "sources":["scryfall-oracle-cards-2026-12-12",
                                       "freeze-v3-rubric-single-rater"]}
            flat.append({"commander":"CHULANE","oracle_id":u["oracle_id"],
                         "card_name":u["card_name"],"bracket":br,"pod_size":"",
                         "status":"RATED","k1":k1,"k2":k2,"k3":k3,"k4":k4,"h":h,
                         "h_round5":round5(h),"holistic":holistic,
                         "confidence":conf,"rationale":brackets[br]["rationale"]})
            for pod in (5,6):
                # Pod-Adjustierung (eigenes Urteil, klein): 6P belohnt
                # Each-Opponent/Wipe, bestraft Single-Target leicht; 5P umgekehrt.
                adj = 0.0
                if pod == 6:
                    if f["each_opp"] or f["wipe"]: adj += 2
                    if f["removal"] and not f["wipe"]: adj -= 1
                    if f["stax"]: adj += 1
                else:
                    if f["each_opp"] or f["wipe"]: adj -= 1
                    if f["removal"] and not f["wipe"]: adj += 1
                podrows.append({"commander":"CHULANE","oracle_id":u["oracle_id"],
                                "card_name":u["card_name"],"bracket":br,
                                "pod_size":pod,"h_pod":round(clip(0,100,h+adj),2),
                                "h_round5":round5(clip(0,100,h+adj)),
                                "pod_adjustment":adj})
        rows.append({"commander":"CHULANE","oracle_id":u["oracle_id"],
                     "card_name":u["card_name"],"brackets":brackets,
                     "provenance":{"rater_id":"blind-rater-chulane-01",
                       "model_version":"Muse Spark (single rater, rubric-coded)",
                       "prompt_hash":prompt_hash,"rated_at":RATED_AT,
                       "blind_attestation":True,
                       "oracle_source":"scryfall-oracle-cards-2026-12-12"}})
    with (OUT/"chulane-blind-rating.jsonl").open("w") as fh:
        for r in rows: fh.write(json.dumps(r,ensure_ascii=False)+"\n")
    with (OUT/"chulane-universe.jsonl").open("w") as fh:
        for u in universe: fh.write(json.dumps(u,ensure_ascii=False)+"\n")
    for name, data in (("chulane-blind-rating.csv",flat),
                       ("chulane-blind-rating-pod5-pod6.csv",podrows)):
        with (OUT/name).open("w",newline="") as fh:
            w = csv.DictWriter(fh,fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
    # Delta/G: ehrlich UNKNOWN (kein Kanal CONTRIBUTING belegbar, s. Bericht)
    with (OUT/"chulane-delta-g.csv").open("w",newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["commander","oracle_id","card_name","bracket","pod_size",
                    "delta","g","g_status","reason"])
        for u in universe:
            for br in ("BR3","BR4","BR5"):
                for pod in (5,6):
                    w.writerow(["CHULANE",u["oracle_id"],u["card_name"],br,pod,
                                "","","BLIND_ONLY",
                                "UNKNOWN: kein U/P/Q-Kanal CONTRIBUTING belegbar "
                                "(pod_size/Strategie/effective_n/p_role bzw. "
                                "P-/Q-Evidenz fehlen); Delta null, nie 0"])
    print(f"rows={len(rows)} flat={len(flat)} pod={len(podrows)} prompt_hash={prompt_hash}")

if __name__ == "__main__":
    main()
