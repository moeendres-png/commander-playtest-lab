"""Reproducible usage-gap and Archidekt co-occurrence audit (Refs #2248, #2254, #2405).

Reads ONLY authorized local repository snapshots (no EDHREC or Archidekt scraping,
no rating mutations, no Studio imports, no private data or raw third-party decklists).

Strict fail-closed invariants:
- Only 100% Oracle-ID-resolved, singleton-legal, deduplicated 100-card lists with a
  verified revision/date or content hash enter inclusion or co-occurrence counts.
- Requested decktype (``decktyp_angefragt``) and actually measured decktype
  (``decktyp_gemessen``) are stored separately and BOTH participate in the primary key.
- Broad unfiltered EDHREC signals are never counted as coverage of a requested archetype.
- Duplicate output keys, ``n > N``, invalid units, non-finite numbers (NaN/Inf), and
  non-null counts on ``fehlt``/``gesperrt`` rows raise ``ValueError`` (fail closed).
- Standard-compliant JSONL written with ``allow_nan=False`` and deterministic key ordering.
- Co-occurrence reports ``N, A, B, AB``, base rates, and suppresses ``lift`` on thin
  samples (``N < 20``) or non-computable/small expected bases (``expected_ab < 1.0``).
- Playgroup.gg keeps "in deck", "brought", "drawn", "cast", and "reached battlefield"
  strictly separate; missing commander/decktype/bracket filters are reported as ``fehlt``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import zipfile
from collections import Counter, defaultdict
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path

from scripts.analysis.option_a_evidence import COMMANDER as CHULANE_NAME
from scripts.analysis.option_a_evidence import rows as extract_deck_rows

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data" / "research"
JUDGMENTS_ZIP = DATA_DIR / "tam-chulane-judgments-20261213" / "research-judgments.zip"

TAM_NAME = "Tam, the Possibility"
BRACKET_ORDER = ("B4", "B5", "B3")
BRACKET_INT = {"B4": 4, "B5": 5, "B3": 3}

REQUESTED_DECKTYPES = {
    TAM_NAME: "planeswalker_superfriends",
    CHULANE_NAME: "ramp_landfall_card_advantage_non_combo",
}

MEASURED_DECKTYPE_BROAD = "commander_all_unfiltered"
MEASURED_DECKTYPE_TAM_ARCH_AUDITED = "planeswalker_superfriends_card_audited"
MEASURED_DECKTYPE_CHU_ARCH_AUDITED = "ramp_landfall_ca_non_combo_card_audited"
MEASURED_DECKTYPE_CHU_EDHREC_AUDITED = "ramp_landfall_ca_non_combo_card_audited"
MEASURED_DECKTYPE_PLAYGROUP_MISSING = "unfiltered_missing_commander_decktype_bracket"

ALLOWED_STATUSES = frozenset({"belegt", "dünn", "fehlt", "gesperrt"})
ALLOWED_UNITS = frozenset(
    {
        "decks",
        "lift_ratio",
        "card_instances_brought",
        "card_instances_drawn",
        "card_instances_cast",
        "card_instances_reached_battlefield",
    }
)

# Chulane infinite-combo screening heuristics (explicitly labelled as heuristic, NOT proof)
CHULANE_COMBO_TITLE_RE = re.compile(
    r"\b(combo|infinite|cedh|food\s*chain|aluren|storm|loop|earthcraft)\b", re.IGNORECASE
)
CHULANE_PLAN_TITLE_RE = re.compile(
    r"\b(land[ -]?fall|ramp|card\s*draw|card\s*advantage|value|bant\s*value)\b", re.IGNORECASE
)
CHULANE_COMBO_ENGINES = frozenset(
    {
        "Aluren",
        "Food Chain",
        "Intruder Alarm",
        "Cloudstone Curio",
        "Earthcraft",
        "Isochron Scepter",
        "Dramatic Reversal",
        "Hullbreaker Horror",
    }
)
CHULANE_BOUNCE_LOOPERS = frozenset(
    {
        "Shrieking Drake",
        "Whitemane Lion",
        "Kor Skyfisher",
        "Dream Stalker",
        "Mana Breach",
    }
)
CHULANE_EDHREC_PLAN_TAGS = frozenset({"Ramp", "Card Draw", "Card Advantage", "Landfall"})

MIN_BELEGT_N = 20

RIGHTS_EDHREC = (
    "EDHREC ToS (2024-08-06): personal/non-commercial use only; automated retrieval "
    "prohibited (sources.py access_status=prohibited). Existing repo snapshot only."
)
RIGHTS_ARCHIDEKT = (
    "Archidekt ToS (2018-09-07): personal use only; automated queries/scripts prohibited "
    "(sources.py access_status=prohibited). Existing repo snapshot only."
)
RIGHTS_PLAYGROUP = (
    "Playgroup.gg Public API OpenAPI states CC BY 4.0 with attribution link (legal review "
    "ungeklärt; sources.py access_status=ok_with_conditions). Authenticated raw games excluded."
)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _is_finite_number(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def validate_gap_record(rec: dict, seen_keys: set[tuple[str, ...]]) -> tuple[str, ...]:
    """Fail-closed validation of one gaps.jsonl record. Returns its unique primary key."""
    pk = (
        str(rec["quelle"]),
        str(rec["commander"]),
        str(rec["decktyp_angefragt"]),
        str(rec["decktyp_gemessen"]),
        str(rec["bracket"]),
        str(rec["oracle_id"]),
        str(rec["metrik"]),
    )
    if pk in seen_keys:
        raise ValueError(f"Duplicate output key: {pk}")

    status = rec.get("status")
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"Invalid status: {status!r}")

    unit = rec.get("einheit")
    if unit not in ALLOWED_UNITS:
        raise ValueError(f"Invalid unit: {unit!r}")

    n_val = rec.get("n")
    big_n = rec.get("N")
    if status in {"fehlt", "gesperrt"}:
        if n_val is not None or big_n is not None:
            raise ValueError(
                f"Missing/blocked status {status!r} must have n=None and N=None, got {n_val!r}/{big_n!r}"
            )
    else:
        if not _is_finite_number(n_val) or not _is_finite_number(big_n):
            raise ValueError(
                f"Non-finite or missing n/N for status {status!r}: {n_val!r}/{big_n!r}"
            )
        if isinstance(big_n, float) or big_n <= 0:
            raise ValueError(f"Denominator N must be positive integer, got {big_n!r}")
        if unit == "decks":
            if isinstance(n_val, float) or n_val < 0 or n_val > big_n:
                raise ValueError(f"Deck count violates 0 <= n <= N: n={n_val!r}, N={big_n!r}")
        elif unit == "lift_ratio" and n_val < 0:
            raise ValueError(f"Negative lift ratio: {n_val!r}")

    seen_keys.add(pk)
    return pk


def _load_oracle_lookup(
    oracle_jsonl: Path,
) -> tuple[dict[str, dict], dict[str, str], dict[str, str]]:
    """Return (oracle_by_id, tam_unique_name, chulane_unique_name) from Scryfall oracle_cards JSONL.

    Does NOT filter by representative printing's ``games`` field because Scryfall oracle-cards
    selects MTGO Vintage Masters printings for several Reserved List staples (e.g. Bayou,
    Tropical Island, Mox Diamond), which are Commander-legal paper cards.
    """
    by_id: dict[str, dict] = {}
    tam_names: dict[str, set[str]] = defaultdict(set)
    chu_names: dict[str, set[str]] = defaultdict(set)
    skip_layouts = {"token", "emblem", "art_series", "reversible_card", "double_faced_token"}
    with oracle_jsonl.open(encoding="utf-8") as handle:
        for line in handle:
            card = json.loads(line)
            oid = card.get("oracle_id")
            if not oid or card.get("layout") in skip_layouts:
                continue
            by_id[oid] = card
            if (card.get("legalities") or {}).get("commander") != "legal":
                continue
            ci = set(card.get("color_identity") or [])
            front = (card.get("card_faces") or [{}])[0].get("name")
            if ci <= set("WUBRG"):
                tam_names[card["name"]].add(oid)
                if front:
                    tam_names[front].add(oid)
            if ci <= set("WUG"):
                chu_names[card["name"]].add(oid)
                if front:
                    chu_names[front].add(oid)
    tam_unique = {n: next(iter(ids)) for n, ids in tam_names.items() if len(ids) == 1}
    chu_unique = {n: next(iter(ids)) for n, ids in chu_names.items() if len(ids) == 1}
    return by_id, tam_unique, chu_unique


def _load_candidate_rosters() -> tuple[list[dict], list[dict]]:
    with zipfile.ZipFile(JUDGMENTS_ZIP) as zf:
        tam = [json.loads(ln) for ln in zf.read("tam.jsonl").splitlines()]
        chu = [json.loads(ln) for ln in zf.read("chulane.jsonl").splitlines()]
    return tam, chu


def _load_owned_oracle_ids(oracle_by_id: dict[str, dict]) -> set[str]:
    """Read owned Oracle IDs from authorized collection_1655 CSVs (strictly separate from ratings)."""
    name_to_oid: dict[str, str] = {}
    front_counts: Counter[str] = Counter()
    for oid, info in oracle_by_id.items():
        nm = info["name"]
        name_to_oid[nm] = oid
        if " // " in nm:
            front_counts[nm.split(" // ", 1)[0]] += 1
    for oid, info in oracle_by_id.items():
        nm = info["name"]
        if " // " in nm:
            front = nm.split(" // ", 1)[0]
            if front_counts[front] == 1 and front not in name_to_oid:
                name_to_oid[front] = oid

    owned: set[str] = set()
    with (DATA_DIR / "collection_1655" / "05_INVENTORY_CURRENT.csv").open(
        encoding="utf-8"
    ) as handle:
        for row in csv.DictReader(handle):
            qty = int(row.get("physical_owned_quantity_lower_bound") or 0)
            nm = (row.get("oracle_name") or "").strip()
            if qty > 0 and nm in name_to_oid:
                owned.add(name_to_oid[nm])
    return owned


def _validate_100_card_oracle_deck(
    cards: list[dict],
    commander_name: str,
    unique_name: dict[str, str],
    oracle_by_id: dict[str, dict],
) -> tuple[Counter[str] | None, set[str], str | None]:
    """Strictly require 100% Oracle-ID resolution, exact 100 cards, commander==1, and singleton rules."""
    if not cards:
        return None, set(), "rejected_incomplete"
    oid_counts: Counter[str] = Counter()
    names: set[str] = set()
    cmdr_qty = 0
    for c in cards:
        qty = c.get("quantity")
        name = c.get("name")
        if type(qty) is not int or qty <= 0 or not isinstance(name, str) or not name.strip():
            return None, set(), "rejected_malformed"
        oid = unique_name.get(name)
        if not oid or oid not in oracle_by_id:
            return None, set(), "rejected_unresolved_oracle"
        oid_counts[oid] += qty
        names.add(name)
        if name == commander_name:
            cmdr_qty += qty
    if sum(oid_counts.values()) != 100 or cmdr_qty != 1:
        return None, set(), "rejected_incomplete"
    for oid, qty in oid_counts.items():
        if qty > 1:
            card = oracle_by_id[oid]
            tline = card.get("type_line") or ""
            otext = card.get("oracle_text") or ""
            cname = card.get("name") or ""
            if not tline.startswith("Basic ") and (
                f"A deck can have any number of cards named {cname}." not in otext
            ):
                return None, set(), "rejected_singleton_violation"
    return oid_counts, names, None


def _screen_chulane_heuristic_non_combo(
    deck: dict,
    card_oids: Counter[str],
    card_names: set[str],
    oracle_by_id: dict[str, dict],
) -> tuple[bool, str]:
    """Heuristic screen for Chulane Ramp/Landfall/CA excluding obvious infinite-combo lists.

    Note: title/tag/card heuristics alone do NOT prove a primary strategy or exhaustively
    exclude infinite combos; output records explicitly label ``decktyp_gemessen`` as heuristic.
    """
    title = str(deck.get("name") or "")
    tags = {str(t) for t in (deck.get("tags") or [])}
    if "Combo" in tags or CHULANE_COMBO_TITLE_RE.search(title):
        return False, "excluded_combo_title_or_tag"
    if (card_names & CHULANE_COMBO_ENGINES) and (card_names & CHULANE_BOUNCE_LOOPERS):
        return False, "excluded_infinite_bounce_shell"
    creatures = sum(
        1
        for oid in card_oids
        if "Creature" in (oracle_by_id[oid].get("type_line") or "")
        and oracle_by_id[oid]["name"] != CHULANE_NAME
    )
    landfall_or_land_ramp = sum(
        1
        for oid in card_oids
        if "landfall" in (oracle_by_id[oid].get("oracle_text") or "").lower()
        or (
            "search your library for a" in (oracle_by_id[oid].get("oracle_text") or "").lower()
            and "land" in (oracle_by_id[oid].get("oracle_text") or "").lower()
        )
    )
    if CHULANE_PLAN_TITLE_RE.search(title) or (creatures >= 23 and landfall_or_land_ramp >= 6):
        return True, "heuristic_screen_passed"
    return False, "plan_not_evidenced"


TAM_SUPERFRIENDS_PAYOFFS = frozenset(
    {
        "Doubling Season",
        "Vorinclex, Monstrous Raider",
        "Ichormoon Gauntlet",
        "The Chain Veil",
        "Oath of Teferi",
        "Carth the Lion",
        "Deepglow Skate",
        "Lae'zel, Vlaakith's Champion",
        "Flux Channeler",
        "Tekuthal, Inquiry Dominus",
        "Spark Double",
        "Arena Rector",
        "Call the Gatewatch",
        "Deploy the Gatewatch",
        "Inexorable Tide",
        "Contagion Engine",
        "Evolution Sage",
        "Rings of Brighthearth",
        "Ripples of Potential",
        "Planewide Celebration",
        "Karn's Bastion",
        "Oath of Nissa",
        "Oath of Ajani",
        "Oath of Gideon",
        "Primevals' Glorious Rebirth",
        "Urza's Ruinous Blast",
        "Djeru, With Eyes Open",
        "Teyo, Geometric Tactician",
        "Commodore Guff",
        "Deification",
        "Onakke Oathkeeper",
        "Semester's End",
        "Brokers Ascendancy",
        "Luxior, Giada's Gift",
        "Thrummingbird",
        "Grateful Apparition",
        "Blightbelly Rat",
        "Experimental Augury",
        "Contentious Plan",
        "Tezzeret's Gambit",
        "Fuel for the Cause",
        "Steady Progress",
        "Norn's Choirmaster",
        "All Will Be One",
        "The Peregrine Dynamo",
        "Resourceful Defense",
        "Clever Concealment",
        "Mila, Crafty Companion // Lukka, Wayward Bonder",
        "Interplanar Beacon",
        "Ignite the Beacon",
        "Urza Assembles the Titans",
        "The Elderspell",
        "Oath of Kaya",
        "Oath of Liliana",
        "Oath of Chandra",
        "Oath of Jace",
        "Gatewatch Beacon",
        "Displacer Kitten",
        "Teferi's Talent",
        "Elspeth's Talent",
        "Rowan's Talent",
        "Liliana's Talent",
        "Chandra's Talent",
        "Vivien's Talent",
        "Garruk's Uprising",
    }
)

TAM_EXTERNAL_COMBO_LINES = (
    (
        "Thoracle_Consult",
        frozenset({"Thassa's Oracle"}),
        frozenset({"Demonic Consultation", "Tainted Pact"}),
    ),
    (
        "Breach_LED",
        frozenset({"Underworld Breach"}),
        frozenset({"Lion's Eye Diamond", "Brain Freeze"}),
    ),
    ("IsoRev", frozenset({"Isochron Scepter"}), frozenset({"Dramatic Reversal"})),
    (
        "FoodChain",
        frozenset({"Food Chain"}),
        frozenset({"Squee, the Immortal", "Misthollow Griffin", "Eternal Scourge"}),
    ),
    (
        "Sanguine_Exquisite",
        frozenset({"Exquisite Blood"}),
        frozenset({"Sanguine Bond", "Vito, Thorn of the Dusk Rose"}),
    ),
)

CHULANE_BOUNCE_LANDS = frozenset(
    {"Simic Growth Chamber", "Azorius Chancery", "Selesnya Sanctuary", "Guildless Commons"}
)
CHULANE_LANDFALL_TOKENS = frozenset(
    {
        "Scute Swarm",
        "Field of the Dead",
        "Rampaging Baloths",
        "Felidar Retreat",
        "Tireless Provisioner",
        "Sporemound",
        "Zendikar's Roil",
        "Emeria Angel",
        "Avenger of Zendikar",
    }
)
CHULANE_LAND_TAPPERS = frozenset(
    {
        "Sakura-Tribe Scout",
        "Llanowar Scout",
        "Walking Atlas",
        "Skyshroud Ranger",
        "Scaled Herbalist",
        "Budoka Gardener // Dokai, Weaver of Life",
    }
)
CHULANE_BIG_DORKS = frozenset(
    {
        "Priest of Titania",
        "Selvala, Heart of the Wilds",
        "Circle of Dreams Druid",
        "Bloom Tender",
        "Faeburrow Elder",
        "Marwyn, the Nurturer",
        "Karametra's Acolyte",
        "Elvish Archdruid",
        "Wirewood Channeler",
        "Sanctum Weaver",
    }
)
CHULANE_SELF_BOUNCERS = frozenset(
    {
        "Shrieking Drake",
        "Whitemane Lion",
        "Kor Skyfisher",
        "Dream Stalker",
        "Stonecloaker",
        "Deputy of Acquittals",
        "Fleetfoot Panther",
        "Quickling",
        "Faerie Impostor",
        "Invasive Species",
    }
)


def audit_tam_deck_plan(
    oid_counts: Counter[str],
    oracle_by_id: dict[str, dict],
) -> tuple[str, str]:
    """Classify a 100-card TAM deck on actual card composition (not titles/tags).

    Returns ``(classification, reason)`` where classification is one of:
    ``bestätigt``, ``gemischt``, ``ausgeschlossen``, ``unklar``.
    """
    pw_qty = 0
    creature_qty = 0
    names: set[str] = set()
    for oid, qty in oid_counts.items():
        info = oracle_by_id[oid]
        nm = info["name"]
        names.add(nm)
        if nm == TAM_NAME:
            continue
        tl = info.get("type_line") or ""
        if "Planeswalker" in tl:
            pw_qty += qty
        elif "Creature" in tl:
            creature_qty += qty
    payoffs = len(names & TAM_SUPERFRIENDS_PAYOFFS)
    ext_combos = [lbl for lbl, s1, s2 in TAM_EXTERNAL_COMBO_LINES if (names & s1) and (names & s2)]
    if pw_qty < 12:
        return "ausgeschlossen", f"pw={pw_qty} (<12), payoffs={payoffs}, cr={creature_qty}"
    if ext_combos:
        return "gemischt", f"pw={pw_qty}, payoffs={payoffs}, external combo {ext_combos}"
    if pw_qty >= 15 and (payoffs >= 6 or pw_qty >= 20) and creature_qty <= 20:
        return "bestätigt", f"pw={pw_qty}, payoffs={payoffs}, cr={creature_qty}, no ext combo"
    if pw_qty < 15:
        return "gemischt", f"low pw={pw_qty} (<15), payoffs={payoffs}, cr={creature_qty}"
    if creature_qty > 20:
        return "gemischt", f"high cr={creature_qty} (>20) alongside pw={pw_qty}"
    return "unklar", f"pw={pw_qty}, payoffs={payoffs}, cr={creature_qty}"


def audit_chulane_deck_plan(
    oid_counts: Counter[str],
    oracle_by_id: dict[str, dict],
) -> tuple[str, str]:
    """Classify a 100-card Chulane deck on actual card composition (not titles/tags).

    Excludes hard infinite-combo lines, self-mill combo wincons, and non-target primary
    plans; separates mixed/hybrid engines (``gemischt``) and borderline lists (``unklar``)
    from confirmed Ramp/Landfall/Card-Advantage non-combo lists (``bestätigt``).
    """
    names: set[str] = set()
    subtypes: Counter[str] = Counter()
    creatures = 0
    enchantments = 0
    landfall = 0
    ramp = 0
    draw = 0
    for oid, qty in oid_counts.items():
        info = oracle_by_id[oid]
        nm = info["name"]
        names.add(nm)
        if nm == CHULANE_NAME:
            continue
        tl = info.get("type_line") or ""
        ot = (info.get("oracle_text") or "").lower()
        if "Creature" in tl:
            creatures += qty
            if "—" in tl:
                for st in tl.split("—", 1)[1].split():
                    subtypes[st] += qty
        elif "Enchantment" in tl:
            enchantments += qty
        if (
            "landfall" in ot
            or "whenever a land you control enters" in ot
            or "play an additional land" in ot
        ):
            landfall += qty
        if ("add {" in ot and "Land" not in tl) or (
            "search your library for a" in ot and "land" in ot
        ):
            ramp += qty
        if "draw a card" in ot or "draw cards" in ot or "draw two" in ot or "draw that many" in ot:
            draw += qty

    hard_combos: list[str] = []
    if "Intruder Alarm" in names:
        hard_combos.append("IntruderAlarm")
    if "Mana Breach" in names and (names & CHULANE_SELF_BOUNCERS):
        hard_combos.append("ManaBreach+Bounce")
    if (
        "Kodama of the East Tree" in names
        and (names & CHULANE_BOUNCE_LANDS)
        and (names & CHULANE_LANDFALL_TOKENS)
    ):
        hard_combos.append("Kodama+BounceLand+LandfallToken")
    if (
        "Retreat to Coralhelm" in names
        and (names & CHULANE_LAND_TAPPERS)
        and (names & CHULANE_BOUNCE_LANDS)
    ):
        hard_combos.append("RetreatCoralhelm+LandTapper+BounceLand")
    if "Ashaya, Soul of the Wild" in names and (names & {"Quirion Ranger", "Scryb Ranger"}):
        hard_combos.append("Ashaya+Ranger")
    if "Deadeye Navigator" in names and (names & {"Peregrine Drake", "Palinchron", "Great Whale"}):
        hard_combos.append("Deadeye+Drake")
    if "Emiel the Blessed" in names and (
        names & {"Derevi, Empyrial Tactician", "Peregrine Drake", "Workhorse", "Brood Monitor"}
    ):
        hard_combos.append("Emiel+Untap/Drake")
    if "Eldrazi Displacer" in names and (
        names & {"Peregrine Drake", "Brood Monitor", "Derevi, Empyrial Tactician"}
    ):
        hard_combos.append("EldraziDisplacer+Drake/Monitor")
    if "Isochron Scepter" in names and "Dramatic Reversal" in names:
        hard_combos.append("IsoRev")
    if (names & {"Staff of Domination", "Umbral Mantle", "Sword of the Paruns"}) and (
        names & CHULANE_BIG_DORKS
    ):
        hard_combos.append("UntapEquip+BigDork")
    if "Devoted Druid" in names and (names & {"Vizier of Remedies", "Swift Reconfiguration"}):
        hard_combos.append("DevotedDruid+Combo")
    if "Heliod, Sun-Crowned" in names and "Walking Ballista" in names:
        hard_combos.append("Heliod+Ballista")
    if "Kinnan, Bonder Prodigy" in names and "Basalt Monolith" in names:
        hard_combos.append("Kinnan+BasaltMonolith")
    if "Preston, the Vanisher" in names and "Felidar Guardian" in names:
        hard_combos.append("Preston+Felidar")
    if (
        "Ghostly Flicker" in names
        and "Peregrine Drake" in names
        and (names & {"Archaeomancer", "Eternal Witness", "Mnemonic Wall", "Salvager of Secrets"})
    ):
        hard_combos.append("GhostlyFlicker+Drake+Recursion")
    if "Squirrel Nest" in names and "Earthcraft" in names:
        hard_combos.append("SquirrelNest+Earthcraft")
    if ("Freed from the Real" in names or "Pemmin's Aura" in names) and (
        names
        & (
            CHULANE_BIG_DORKS
            | {
                "Birds of Paradise",
                "Noble Hierarch",
                "Incubation Druid",
                "Kiora's Follower",
                "Ilysian Caryatid",
                "Paradise Druid",
            }
        )
    ):
        hard_combos.append("Freed/Pemmins+ManaDork")
    self_mill = sorted(
        names & {"Thassa's Oracle", "Laboratory Maniac", "Jace, Wielder of Mysteries"}
    )
    if self_mill:
        hard_combos.append("SelfMillWincon:" + ",".join(self_mill))
    engines = sorted(
        names & {"Aluren", "Cloudstone Curio", "Food Chain", "Earthcraft", "Equilibrium"}
    )
    if engines:
        hard_combos.append("Engine:" + ",".join(engines))

    if hard_combos:
        return "ausgeschlossen", f"infinite/self-mill combo: {', '.join(hard_combos)}"

    top_tribe, tribe_cnt = subtypes.most_common(1)[0] if subtypes else ("None", 0)
    if top_tribe != "Human" and tribe_cnt >= 20:
        return "ausgeschlossen", f"tribal primary plan ({top_tribe}:{tribe_cnt})"
    if top_tribe == "Eldrazi" and tribe_cnt >= 12:
        return "ausgeschlossen", f"tribal primary plan ({top_tribe}:{tribe_cnt})"
    if "Hullbreaker Horror" in names:
        return "gemischt", "Hullbreaker Horror combo-adjacent topend"
    if "Helix Pinnacle" in names:
        return (
            "gemischt",
            f"alternate wincon Helix Pinnacle (lf={landfall}, rmp={ramp}, drw={draw})",
        )
    if "Retreat to Coralhelm" in names and (names & CHULANE_LAND_TAPPERS):
        return "gemischt", "Retreat to Coralhelm + land tapper (partial combo shell)"
    if enchantments >= 18:
        return "gemischt", f"enchantress hybrid (ench={enchantments})"
    if landfall <= 2 and ramp <= 8 and draw <= 8:
        return "unklar", f"weak ramp/landfall/CA signals (lf={landfall}, rmp={ramp}, drw={draw})"
    if landfall <= 2 and ramp <= 6:
        return "ausgeschlossen", f"non-ramp/landfall plan (lf={landfall}, rmp={ramp}, drw={draw})"
    if (names & CHULANE_SELF_BOUNCERS) and (
        names & {"Lotus Cobra", "Tireless Provisioner", "Chakram Retriever", "Village Bell-Ringer"}
    ):
        return "gemischt", f"finite bounce+mana engine (lf={landfall}, rmp={ramp}, drw={draw})"
    if landfall >= 4 and (ramp >= 8 or draw >= 8):
        return (
            "bestätigt",
            f"ramp/landfall/CA verified (lf={landfall}, rmp={ramp}, drw={draw}, cr={creatures})",
        )
    if ramp >= 10 and draw >= 8:
        return (
            "bestätigt",
            f"ramp/CA verified (lf={landfall}, rmp={ramp}, drw={draw}, cr={creatures})",
        )
    return (
        "unklar",
        f"borderline plan signals (lf={landfall}, rmp={ramp}, drw={draw}, cr={creatures})",
    )


def _parse_iso_timestamp(val: object) -> datetime | None:
    """Parse an ISO-8601 timestamp into a timezone-aware UTC datetime, or None if invalid."""
    if not isinstance(val, str) or not val.strip():
        return None
    s = val.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def deduplicate_archidekt_cohort(
    candidates: list[dict],
) -> tuple[list[dict], dict[str, int], list[dict]]:
    """Ensure each Archidekt deck (stable source_id) counts at most once per cohort.

    Predefined revision selection rule for a stable ``source_id`` with multiple valid revisions:
    1. If all revisions for ``source_id`` have identical ``content_hash``, collapse to one entry
       (``duplicate_same_source_id_identical_content``).
    2. If revisions for ``source_id`` differ in ``content_hash``:
       - Parse each revision's ``revision_ts`` (``updated_at`` -> fallback ``created_at``) as UTC.
       - If every revision has a valid timestamp AND there is a strictly unique latest timestamp,
         select the latest valid revision (``superseded_revisions_removed``).
       - Otherwise (missing/unparseable timestamp on any conflicting revision, or tied latest
         timestamp across different ``content_hash``es), fail closed: exclude the conflicting
         ``source_id`` from the cohort and report it in ``conflicts``
         (``unresolvable_source_id_conflicts``).
    3. Across distinct ``source_id``s, collapse exact 100-card content clones
       (``duplicates_removed``) deterministically by ``source_id``.
    """
    dedup_stats: Counter[str] = Counter()
    conflicts: list[dict] = []
    by_source_id: dict[str, list[dict]] = defaultdict(list)

    for entry in candidates:
        sid = entry.get("source_id")
        if sid is None or not str(sid).strip():
            dedup_stats["rejected_missing_source_id"] += 1
            continue
        by_source_id[str(sid).strip()].append(entry)

    resolved_by_sid: list[dict] = []
    for sid in sorted(by_source_id):
        revs = by_source_id[sid]
        if len(revs) == 1:
            resolved_by_sid.append(revs[0])
            continue

        unique_hashes = {r["content_hash"] for r in revs}
        if len(unique_hashes) == 1:
            # Identical 100-card list repeated under the same source_id
            revs_sorted = sorted(
                revs,
                key=lambda r: (
                    _parse_iso_timestamp(r.get("revision_ts")) or datetime.min.replace(tzinfo=UTC),
                    str(r.get("revision_ts") or ""),
                ),
                reverse=True,
            )
            resolved_by_sid.append(revs_sorted[0])
            dedup_stats["duplicate_same_source_id_identical_content"] += len(revs) - 1
            continue

        # Distinct content hashes under the same source_id -> require strict unique latest timestamp
        parsed = [(_parse_iso_timestamp(r.get("revision_ts")), r) for r in revs]
        if any(dt is None for dt, _ in parsed):
            dedup_stats["unresolvable_source_id_conflicts"] += 1
            conflicts.append(
                {
                    "source_id": sid,
                    "reason": "missing_or_invalid_timestamp_on_conflicting_revisions",
                    "revision_count": len(revs),
                    "timestamps": sorted(str(r.get("revision_ts")) for r in revs),
                    "content_hashes": sorted(unique_hashes),
                }
            )
            continue

        max_dt = max(dt for dt, _ in parsed if dt is not None)
        latest_revs = [r for dt, r in parsed if dt == max_dt]
        latest_hashes = {r["content_hash"] for r in latest_revs}
        if len(latest_hashes) > 1:
            dedup_stats["unresolvable_source_id_conflicts"] += 1
            conflicts.append(
                {
                    "source_id": sid,
                    "reason": "tied_latest_timestamp_different_content",
                    "revision_count": len(revs),
                    "timestamps": sorted(str(r.get("revision_ts")) for r in revs),
                    "content_hashes": sorted(latest_hashes),
                }
            )
            continue

        # Strictly unique latest revision (even if exact duplicate of latest existed)
        resolved_by_sid.append(latest_revs[0])
        dedup_stats["superseded_revisions_removed"] += len(revs) - 1

    # Deduplicate exact 100-card content clones across distinct source_ids
    final_decks: list[dict] = []
    seen_hashes: set[str] = set()
    for entry in sorted(resolved_by_sid, key=lambda r: (str(r["source_id"]), r["content_hash"])):
        ch = entry["content_hash"]
        if ch in seen_hashes:
            dedup_stats["duplicates_removed"] += 1
            continue
        seen_hashes.add(ch)
        final_decks.append(entry)

    return final_decks, dict(sorted(dedup_stats.items())), conflicts


def load_verified_archidekt_tam(
    oracle_by_id: dict[str, dict],
    tam_unique: dict[str, str],
) -> tuple[
    dict[str, list[dict]],
    dict[str, dict[str, int]],
    str,
    dict[str, list[dict]],
    dict[str, dict],
]:
    """Load strictly 100%-Oracle-resolved, source-ID-deduplicated 100-card TAM Archidekt decks."""
    digest = hashlib.sha256()
    raw_decks: list[dict] = []
    for idx in range(1, 11):
        fpath = DATA_DIR / "tam_evidence_20261211" / f"tam_archidekt_decks_{idx}.json"
        blob = fpath.read_bytes()
        digest.update(blob)
        raw_decks.extend(json.loads(blob)["decks"])

    valid_candidates: dict[str, list[dict]] = {b: [] for b in BRACKET_ORDER}
    stats: dict[str, Counter[str]] = {b: Counter() for b in BRACKET_ORDER}

    for deck in raw_decks:
        b_int = deck.get("bracket_reported")
        b_label = f"B{b_int}" if b_int in (3, 4, 5) else None
        if b_label not in valid_candidates:
            continue
        stats[b_label]["raw"] += 1
        sid = deck.get("id")
        rev_ts = deck.get("updated_at") or deck.get("created_at")
        if sid is None or not str(sid).strip():
            stats[b_label]["rejected_missing_source_id"] += 1
            continue
        if not (rev_ts or deck.get("fingerprint")):
            stats[b_label]["rejected_no_date_or_hash"] += 1
            continue
        cards = extract_deck_rows(deck, "tam")
        oid_counts, names, err = _validate_100_card_oracle_deck(
            cards or [], TAM_NAME, tam_unique, oracle_by_id
        )
        if err or oid_counts is None:
            stats[b_label][err or "rejected_incomplete"] += 1
            continue
        fp = tuple(sorted(oid_counts.items()))
        valid_candidates[b_label].append(
            {
                "source_id": str(sid).strip(),
                "revision_ts": rev_ts,
                "content_hash": hashlib.sha256(str(fp).encode()).hexdigest()[:16],
                "oracle_ids": set(oid_counts.keys()),
                "oid_counts": oid_counts,
                "names": names,
                "deck": deck,
            }
        )

    verified: dict[str, list[dict]] = {b: [] for b in BRACKET_ORDER}
    conflicts_by_b: dict[str, list[dict]] = {b: [] for b in BRACKET_ORDER}
    plan_audit: dict[str, dict] = {}
    for b_label in BRACKET_ORDER:
        deduped, d_stats, d_conflicts = deduplicate_archidekt_cohort(valid_candidates[b_label])
        stats[b_label].update(d_stats)
        conflicts_by_b[b_label] = d_conflicts
        audit_counts: Counter[str] = Counter()
        audit_entries: list[dict] = []
        for entry in deduped:
            cls, why = audit_tam_deck_plan(entry["oid_counts"], oracle_by_id)
            audit_counts[cls] += 1
            stats[b_label][f"plan_{cls}"] += 1
            audit_entries.append(
                {
                    "id": entry["source_id"],
                    "content_hash": entry["content_hash"],
                    "classification": cls,
                    "reason": why,
                }
            )
            if cls != "bestätigt":
                continue
            stats[b_label]["verified_unique"] += 1
            verified[b_label].append(
                {
                    "source_id": entry["source_id"],
                    "content_hash": entry["content_hash"],
                    "updated_at": entry["revision_ts"],
                    "oracle_ids": entry["oracle_ids"],
                }
            )
        plan_audit[b_label] = {
            "counts": dict(sorted(audit_counts.items())),
            "decks": audit_entries,
        }
    return (
        verified,
        {b: dict(sorted(c.items())) for b, c in stats.items()},
        digest.hexdigest(),
        conflicts_by_b,
        plan_audit,
    )


def load_verified_archidekt_chulane(
    oracle_by_id: dict[str, dict],
    chu_unique: dict[str, str],
) -> tuple[
    dict[str, list[dict]],
    dict[str, dict[str, int]],
    dict[str, str],
    dict[str, list[dict]],
    dict[str, dict],
]:
    """Load strictly 100%-Oracle-resolved, source-ID-deduplicated, card-plan-audited Chulane Archidekt decks."""
    folder_map = {"B4": "bracket4", "B5": "bracket5", "B3": "bracket3"}
    verified: dict[str, list[dict]] = {b: [] for b in BRACKET_ORDER}
    stats: dict[str, Counter[str]] = {b: Counter() for b in BRACKET_ORDER}
    hashes: dict[str, str] = {}
    conflicts_by_b: dict[str, list[dict]] = {b: [] for b in BRACKET_ORDER}
    plan_audit: dict[str, dict] = {}

    for b_label in BRACKET_ORDER:
        folder = DATA_DIR / "chulane_corpus" / "archidekt" / folder_map[b_label]
        digest = hashlib.sha256()
        valid_candidates: list[dict] = []
        for fpath in sorted(folder.glob("*.json")):
            blob = fpath.read_bytes()
            digest.update(blob)
            deck = json.loads(blob)
            stats[b_label]["raw"] += 1
            if deck.get("bracket") != BRACKET_INT[b_label]:
                stats[b_label]["rejected_bracket_mismatch"] += 1
                continue
            sid = deck.get("id")
            rev_ts = deck.get("updated_at") or deck.get("updatedAt") or deck.get("created_at")
            if sid is None or not str(sid).strip():
                stats[b_label]["rejected_missing_source_id"] += 1
                continue
            if not rev_ts:
                stats[b_label]["rejected_no_date_or_hash"] += 1
                continue
            cards = extract_deck_rows(deck, "archidekt")
            oid_counts, names, err = _validate_100_card_oracle_deck(
                cards or [], CHULANE_NAME, chu_unique, oracle_by_id
            )
            if err or oid_counts is None:
                stats[b_label][err or "rejected_incomplete"] += 1
                continue
            fp = tuple(sorted(oid_counts.items()))
            valid_candidates.append(
                {
                    "source_id": str(sid).strip(),
                    "revision_ts": rev_ts,
                    "content_hash": hashlib.sha256(str(fp).encode()).hexdigest()[:16],
                    "oracle_ids": set(oid_counts.keys()),
                    "oid_counts": oid_counts,
                    "names": names,
                    "deck": deck,
                }
            )
        deduped, d_stats, d_conflicts = deduplicate_archidekt_cohort(valid_candidates)
        stats[b_label].update(d_stats)
        conflicts_by_b[b_label] = d_conflicts
        audit_counts: Counter[str] = Counter()
        audit_entries: list[dict] = []
        for entry in deduped:
            included, reason = _screen_chulane_heuristic_non_combo(
                entry["deck"], entry["oid_counts"], entry["names"], oracle_by_id
            )
            if not included:
                stats[b_label][reason] += 1
                continue
            cls, why = audit_chulane_deck_plan(entry["oid_counts"], oracle_by_id)
            audit_counts[cls] += 1
            stats[b_label][f"plan_{cls}"] += 1
            audit_entries.append(
                {
                    "id": entry["source_id"],
                    "content_hash": entry["content_hash"],
                    "classification": cls,
                    "reason": why,
                }
            )
            if cls != "bestätigt":
                continue
            stats[b_label]["verified_unique"] += 1
            verified[b_label].append(
                {
                    "source_id": entry["source_id"],
                    "content_hash": entry["content_hash"],
                    "updated_at": entry["revision_ts"],
                    "oracle_ids": entry["oracle_ids"],
                }
            )
        plan_audit[b_label] = {
            "counts": dict(sorted(audit_counts.items())),
            "decks": audit_entries,
        }
        hashes[b_label] = digest.hexdigest()
    return (
        verified,
        {b: dict(sorted(c.items())) for b, c in stats.items()},
        hashes,
        conflicts_by_b,
        plan_audit,
    )


def load_verified_edhrec_corpus_chulane(
    oracle_by_id: dict[str, dict],
    chu_unique: dict[str, str],
) -> tuple[dict[str, list[dict]], dict[str, dict[str, int]], dict[str, str], dict[str, dict]]:
    """Load strictly 100%-Oracle-resolved, deduplicated, card-plan-audited Chulane EDHREC corpus decklists."""
    folder_map = {"B4": "optimized", "B5": "cedh", "B3": "upgraded"}
    verified: dict[str, list[dict]] = {b: [] for b in BRACKET_ORDER}
    stats: dict[str, Counter[str]] = {b: Counter() for b in BRACKET_ORDER}
    hashes: dict[str, str] = {}
    plan_audit: dict[str, dict] = {}

    for b_label in BRACKET_ORDER:
        folder = DATA_DIR / "chulane_corpus" / "edhrec" / folder_map[b_label]
        digest = hashlib.sha256()
        seen_fp: set[tuple[tuple[str, int], ...]] = set()
        audit_counts: Counter[str] = Counter()
        audit_entries: list[dict] = []
        for fpath in sorted(folder.glob("*.json")):
            blob = fpath.read_bytes()
            digest.update(blob)
            deck = json.loads(blob)
            stats[b_label]["raw"] += 1
            if deck.get("bracket") != BRACKET_INT[b_label] or not deck.get("urlhash"):
                stats[b_label]["rejected_scope_or_hash"] += 1
                continue
            cards = extract_deck_rows(deck, "edhrec")
            oid_counts, names, err = _validate_100_card_oracle_deck(
                cards or [], CHULANE_NAME, chu_unique, oracle_by_id
            )
            if err or oid_counts is None:
                stats[b_label][err or "rejected_incomplete"] += 1
                continue
            fp = tuple(sorted(oid_counts.items()))
            if fp in seen_fp:
                stats[b_label]["duplicates_removed"] += 1
                continue
            seen_fp.add(fp)
            tags = {str(t) for t in (deck.get("tags") or [])}
            if "Combo" in tags or (
                (names & CHULANE_COMBO_ENGINES) and (names & CHULANE_BOUNCE_LOOPERS)
            ):
                stats[b_label]["excluded_combo"] += 1
                continue
            if not (tags & CHULANE_EDHREC_PLAN_TAGS):
                stats[b_label]["plan_tag_absent"] += 1
                continue
            chash = hashlib.sha256(str(fp).encode()).hexdigest()[:16]
            cls, why = audit_chulane_deck_plan(oid_counts, oracle_by_id)
            audit_counts[cls] += 1
            stats[b_label][f"plan_{cls}"] += 1
            audit_entries.append(
                {
                    "id": str(deck["urlhash"]),
                    "content_hash": chash,
                    "classification": cls,
                    "reason": why,
                }
            )
            if cls != "bestätigt":
                continue
            stats[b_label]["verified_unique"] += 1
            verified[b_label].append(
                {
                    "source_id": str(deck["urlhash"]),
                    "content_hash": chash,
                    "oracle_ids": set(oid_counts.keys()),
                }
            )
        plan_audit[b_label] = {
            "counts": dict(sorted(audit_counts.items())),
            "decks": audit_entries,
        }
        hashes[b_label] = digest.hexdigest()
    return (
        verified,
        {b: dict(sorted(c.items())) for b, c in stats.items()},
        hashes,
        plan_audit,
    )


def load_edhrec_tam_broad(
    tam_unique: dict[str, str],
) -> tuple[dict[str, dict[str, dict]], dict[str, int], dict[str, str]]:
    """Load authorized broad (unfiltered by decktype) TAM EDHREC bracket exports with explicit lift."""
    by_b: dict[str, dict[str, dict]] = {}
    denoms: dict[str, int] = {}
    hashes: dict[str, str] = {}
    b_denom_key = {"B4": "optimized_B4", "B5": "cedh_B5", "B3": "upgraded_B3"}
    for b_label in BRACKET_ORDER:
        b_int = BRACKET_INT[b_label]
        fpath = DATA_DIR / "tam_evidence_20261211" / f"tam_bracket_signals_b{b_int}.json"
        hashes[b_label] = _sha256_file(fpath)
        data = json.loads(fpath.read_text(encoding="utf-8"))
        denoms[b_label] = int(data["denominators"][b_denom_key[b_label]])
        card_map: dict[str, dict] = {}
        for row in data["rows"]:
            oid = tam_unique.get(row["card"])
            if not oid:
                continue
            card_map.setdefault(
                oid,
                {
                    "num_decks": int(row["num_decks"]),
                    "potential_decks": int(row["potential_decks"]),
                    "lift": float(row["lift"]) if row.get("lift") is not None else None,
                    "snapshot_date": row.get("snapshot_date") or "2026-11-17",
                },
            )
        by_b[b_label] = card_map
    return by_b, denoms, hashes


def load_edhrec_chulane_broad(
    chu_unique: dict[str, str],
) -> tuple[dict[str, dict[str, dict]], dict[str, int | None], dict[str, str]]:
    """Load authorized broad (unfiltered by decktype) Chulane EDHREC bracket exports with explicit lift."""
    file_map = {
        "B4": "commander_bracket_signals_optimized.csv",
        "B5": "commander_bracket_signals_cedh.csv",
        "B3": "commander_bracket_signals_upgraded.csv",
    }
    by_b: dict[str, dict[str, dict]] = {}
    denoms: dict[str, int | None] = {}
    hashes: dict[str, str] = {}
    for b_label in BRACKET_ORDER:
        fpath = DATA_DIR / "edhrec_20261115" / file_map[b_label]
        hashes[b_label] = _sha256_file(fpath)
        card_map: dict[str, dict] = {}
        max_pot: int | None = None
        with fpath.open(encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row.get("commander_name") != CHULANE_NAME:
                    continue
                oid = chu_unique.get(row["card_name"])
                if not oid:
                    continue
                num_d = int(row["num_decks"]) if row.get("num_decks") else None
                pot_d = int(row["potential_decks"]) if row.get("potential_decks") else None
                lift_v = float(row["lift"]) if row.get("lift") not in (None, "") else None
                if pot_d is not None and (max_pot is None or pot_d > max_pot):
                    max_pot = pot_d
                card_map.setdefault(
                    oid,
                    {
                        "num_decks": num_d,
                        "potential_decks": pot_d,
                        "lift": lift_v,
                        "snapshot_date": "2026-11-15",
                    },
                )
        by_b[b_label] = card_map
        denoms[b_label] = max_pot
    return by_b, denoms, hashes


def compute_archidekt_cooccurrence(
    verified_decks: list[dict],
    commander_oid: str,
    oracle_by_id: dict[str, dict],
    top_k: int = 20,
    min_lift_n: int = MIN_BELEGT_N,
) -> dict:
    """Compute N, A, B, AB, base rates, and lift (suppressed on thin, degenerate, or small bases).

    Uses ONLY the exact same 100%-Oracle-resolved, deduplicated 100-card lists.
    Never treats raw AB count as lift. Reports ``lift_computable: True`` ONLY when
    at least one pair actually has a non-null, reliable lift value.
    """
    n_lists = len(verified_decks)
    if n_lists == 0:
        return {
            "N": 0,
            "lift_computable": False,
            "evaluable_lift_pairs": 0,
            "suppressed_pairs": 0,
            "pairs": [],
        }
    card_counts: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    for deck in verified_decks:
        non_cmdr = sorted(oid for oid in deck["oracle_ids"] if oid != commander_oid)
        for oid in non_cmdr:
            card_counts[oid] += 1
        for a, b in combinations(non_cmdr, 2):
            pair_counts[(a, b)] += 1

    def is_basic(oid: str) -> bool:
        return (oracle_by_id.get(oid, {}).get("type_line") or "").startswith("Basic ")

    candidates = []
    for (a, b), ab in pair_counts.items():
        if is_basic(a) or is_basic(b):
            continue
        ca = card_counts[a]
        cb = card_counts[b]
        base_a = ca / n_lists
        base_b = cb / n_lists
        base_ab = base_a * base_b
        obs_ab = ab / n_lists
        expected_ab = (ca * cb) / n_lists
        if n_lists < min_lift_n:
            lift_val = None
            suppressed_reason = f"thin_sample_N_lt_{min_lift_n}"
        elif ca == 0 or cb == 0:
            lift_val = None
            suppressed_reason = "degenerate_2x2_zero_marginal"
        elif ca == n_lists or cb == n_lists:
            lift_val = None
            suppressed_reason = "degenerate_2x2_constant_marginal"
        elif expected_ab < 1.0:
            lift_val = None
            suppressed_reason = "expected_ab_lt_1"
        else:
            lift_val = round(obs_ab / base_ab, 4)
            suppressed_reason = None
        candidates.append(
            {
                "card_a": oracle_by_id[a]["name"],
                "oracle_id_a": a,
                "card_b": oracle_by_id[b]["name"],
                "oracle_id_b": b,
                "N": n_lists,
                "A": ca,
                "B": cb,
                "AB": ab,
                "base_rate_a": round(base_a, 4),
                "base_rate_b": round(base_b, 4),
                "base_rate_ab": round(base_ab, 4),
                "observed_rate_ab": round(obs_ab, 4),
                "lift": lift_val,
                "lift_suppressed_reason": suppressed_reason,
            }
        )

    # Sort by lift (when computable) with AB tie-break; never present raw AB as lift
    candidates.sort(
        key=lambda r: (
            r["lift"] is not None,
            r["lift"] if r["lift"] is not None else -1.0,
            r["AB"],
            r["card_a"],
            r["card_b"],
        ),
        reverse=True,
    )
    evaluable_lift_pairs = sum(1 for r in candidates if r["lift"] is not None)
    return {
        "N": n_lists,
        "lift_computable": evaluable_lift_pairs > 0,
        "evaluable_lift_pairs": evaluable_lift_pairs,
        "suppressed_pairs": len(candidates) - evaluable_lift_pairs,
        "pairs": candidates[:top_k],
    }


def build_gaps_and_summaries(
    oracle_jsonl: Path,
    out_gaps_jsonl: Path,
    out_summary_json: Path,
    out_cooccurrence_json: Path,
    abrufdatum: str = "2026-12-14",
) -> dict:
    """Build gaps.jsonl, coverage summary, and Archidekt co-occurrence with fail-closed validation."""
    oracle_by_id, tam_unique, chu_unique = _load_oracle_lookup(oracle_jsonl)
    tam_roster, chu_roster = _load_candidate_rosters()
    owned_oids = _load_owned_oracle_ids(oracle_by_id)

    tam_arch, tam_arch_stats, tam_arch_hash, tam_arch_conflicts, tam_arch_audit = (
        load_verified_archidekt_tam(oracle_by_id, tam_unique)
    )
    chu_arch, chu_arch_stats, chu_arch_hashes, chu_arch_conflicts, chu_arch_audit = (
        load_verified_archidekt_chulane(oracle_by_id, chu_unique)
    )
    chu_edh_corp, chu_edh_corp_stats, chu_edh_corp_hashes, chu_edh_corp_audit = (
        load_verified_edhrec_corpus_chulane(oracle_by_id, chu_unique)
    )
    tam_edh_broad, tam_edh_denoms, tam_edh_hashes = load_edhrec_tam_broad(tam_unique)
    chu_edh_broad, chu_edh_denoms, chu_edh_hashes = load_edhrec_chulane_broad(chu_unique)

    tam_arch_hits: dict[str, Counter[str]] = {}
    chu_arch_hits: dict[str, Counter[str]] = {}
    chu_edh_corp_hits: dict[str, Counter[str]] = {}
    for b_label in BRACKET_ORDER:
        c_t: Counter[str] = Counter()
        for d in tam_arch[b_label]:
            c_t.update(d["oracle_ids"])
        tam_arch_hits[b_label] = c_t

        c_c: Counter[str] = Counter()
        for d in chu_arch[b_label]:
            c_c.update(d["oracle_ids"])
        chu_arch_hits[b_label] = c_c

        c_ec: Counter[str] = Counter()
        for d in chu_edh_corp[b_label]:
            c_ec.update(d["oracle_ids"])
        chu_edh_corp_hits[b_label] = c_ec

    tam_cmdr_oid = tam_unique[TAM_NAME]
    chu_cmdr_oid = chu_unique[CHULANE_NAME]
    cooccurrence = {
        "tam": {
            b: compute_archidekt_cooccurrence(tam_arch[b], tam_cmdr_oid, oracle_by_id)
            for b in BRACKET_ORDER
        },
        "chulane": {
            b: compute_archidekt_cooccurrence(chu_arch[b], chu_cmdr_oid, oracle_by_id)
            for b in BRACKET_ORDER
        },
    }

    # Finder candidate readiness summary (strictly separating ownership, price_source, rating_status)
    finder_candidates: dict[str, dict[str, int]] = {}
    for slug, roster, hits_map in (
        ("tam", tam_roster, tam_arch_hits),
        ("chulane", chu_roster, chu_arch_hits),
    ):
        for b_label in BRACKET_ORDER:
            seen_in_b = {oid for oid, cnt in hits_map[b_label].items() if cnt >= 2}
            owned_hits = sum(
                1 for r in roster if r["oracle_id"] in seen_in_b and r["oracle_id"] in owned_oids
            )
            unowned_hits = sum(
                1
                for r in roster
                if r["oracle_id"] in seen_in_b and r["oracle_id"] not in owned_oids
            )
            reviewed_hits = sum(
                1 for r in roster if r["oracle_id"] in seen_in_b and r["review"] == "reviewed"
            )
            single_hits = sum(
                1 for r in roster if r["oracle_id"] in seen_in_b and r["review"] == "single"
            )
            finder_candidates[f"{slug}|{b_label}"] = {
                "cards_with_ge2_archidekt_hits": len(seen_in_b & {r["oracle_id"] for r in roster}),
                "owned_in_collection_1655": owned_hits,
                "unowned_price_unknown_in_repo": unowned_hits,
                "rating_status_reviewed": reviewed_hits,
                "rating_status_single": single_hits,
            }

    seen_keys: set[tuple[str, ...]] = set()
    summary_counts: dict[str, Counter[str]] = defaultdict(Counter)
    total_lines = 0

    pg_metrics = (
        (
            "playgroup_decks_with_card",
            "decks",
            "Decks running the card ('im Deck'); denominator: tracked decks in scope (distinct from brought/drawn/cast/battlefield).",
        ),
        (
            "playgroup_cards_brought",
            "card_instances_brought",
            "Card instances brought into games ('mitgebracht'); denominator: player game entries in scope.",
        ),
        (
            "playgroup_cards_drawn",
            "card_instances_drawn",
            "Card instances drawn ('gezogen'); denominator: card instances brought.",
        ),
        (
            "playgroup_cards_cast",
            "card_instances_cast",
            "Card instances cast ('gewirkt'); denominator: card instances drawn.",
        ),
        (
            "playgroup_cards_reached_battlefield",
            "card_instances_reached_battlefield",
            "Card instances reaching the battlefield ('Schlachtfeld erreicht'); denominator: card instances drawn.",
        ),
    )

    out_gaps_jsonl.parent.mkdir(parents=True, exist_ok=True)
    with out_gaps_jsonl.open("w", encoding="utf-8", newline="\n") as out:

        def emit(rec: dict) -> None:
            nonlocal total_lines
            validate_gap_record(rec, seen_keys)
            out.write(json.dumps(rec, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n")
            total_lines += 1
            grp_key = (
                f"{rec['quelle']}|{rec['commander']}|{rec['decktyp_angefragt']}|"
                f"{rec['decktyp_gemessen']}|{rec['bracket']}|{rec['metrik']}"
            )
            summary_counts[grp_key][rec["status"]] += 1

        for commander, roster in ((TAM_NAME, tam_roster), (CHULANE_NAME, chu_roster)):
            decktyp_req = REQUESTED_DECKTYPES[commander]
            is_tam = commander == TAM_NAME

            for b_label in BRACKET_ORDER:
                # --- 1A. EDHREC broad (unfiltered by decktype; NEVER counted as archetype coverage) ---
                edh_map = tam_edh_broad[b_label] if is_tam else chu_edh_broad[b_label]
                edh_hash = tam_edh_hashes[b_label] if is_tam else chu_edh_hashes[b_label]
                edh_default_date = "2026-11-17" if is_tam else "2026-11-15"
                edh_slug = "tam-the-possibility" if is_tam else "chulane-teller-of-tales"
                edh_var = {"B4": "optimized", "B5": "cedh", "B3": "upgraded"}[b_label]
                edh_link = f"https://edhrec.com/commanders/{edh_slug}/{edh_var}"
                edh_bezug = (
                    f"EDHREC {commander} {edh_var} ({b_label}) broad unfiltered commander export "
                    f"vs. EDHREC color-identity baseline (NOT archetype-filtered)"
                )

                for row in roster:
                    oid = row["oracle_id"]
                    hit = edh_map.get(oid)
                    edh_date = (hit.get("snapshot_date") if hit else None) or edh_default_date

                    if hit is not None and hit["num_decks"] is not None and hit["potential_decks"]:
                        pot = hit["potential_decks"]
                        st_inc = "belegt" if pot >= MIN_BELEGT_N else "dünn"
                        n_inc, big_n_inc = hit["num_decks"], pot
                    else:
                        st_inc, n_inc, big_n_inc = "gesperrt", None, None

                    emit(
                        {
                            "quelle": "edhrec",
                            "commander": commander,
                            "decktyp_angefragt": decktyp_req,
                            "decktyp_gemessen": MEASURED_DECKTYPE_BROAD,
                            "bracket": b_label,
                            "oracle_id": oid,
                            "metrik": "edhrec_inclusion",
                            "quellenlink": edh_link,
                            "datenstand": edh_date,
                            "abrufdatum": abrufdatum,
                            "version_oder_hash": edh_hash,
                            "filter": {
                                "commander": commander,
                                "bracket": b_label,
                                "decktyp_gefiltert": False,
                                "endloskombo_ausgeschlossen": False,
                                "kategorie_gedeckelt": True,
                            },
                            "einheit": "decks",
                            "n": n_inc,
                            "N": big_n_inc,
                            "bezugsgruppe": edh_bezug,
                            "metrikdefinition": (
                                "EDHREC num_decks / potential_decks in broad unfiltered commander "
                                "bracket export (never counted as archetype-filtered coverage)."
                            ),
                            "nutzungsrechte": RIGHTS_EDHREC,
                            "status": st_inc,
                        }
                    )

                    if hit is not None and hit["lift"] is not None and hit["potential_decks"]:
                        pot = hit["potential_decks"]
                        st_lift = "belegt" if pot >= MIN_BELEGT_N else "dünn"
                        n_lift, big_n_lift = round(hit["lift"], 6), pot
                    else:
                        st_lift, n_lift, big_n_lift = "gesperrt", None, None

                    emit(
                        {
                            "quelle": "edhrec",
                            "commander": commander,
                            "decktyp_angefragt": decktyp_req,
                            "decktyp_gemessen": MEASURED_DECKTYPE_BROAD,
                            "bracket": b_label,
                            "oracle_id": oid,
                            "metrik": "edhrec_lift",
                            "quellenlink": edh_link,
                            "datenstand": edh_date,
                            "abrufdatum": abrufdatum,
                            "version_oder_hash": edh_hash,
                            "filter": {
                                "commander": commander,
                                "bracket": b_label,
                                "decktyp_gefiltert": False,
                                "endloskombo_ausgeschlossen": False,
                                "alter_synergy_wert_uebernommen": False,
                            },
                            "einheit": "lift_ratio",
                            "n": n_lift,
                            "N": big_n_lift,
                            "bezugsgruppe": edh_bezug,
                            "metrikdefinition": (
                                "Explicit EDHREC lift field in broad unfiltered commander export; "
                                "legacy synergy score is never renamed or copied as lift."
                            ),
                            "nutzungsrechte": RIGHTS_EDHREC,
                            "status": st_lift,
                        }
                    )

                # --- 1B. EDHREC archetype-filtered gap (Chulane corpus tag-screened vs TAM blocked) ---
                if not is_tam:
                    ec_n = len(chu_edh_corp[b_label])
                    ec_hits = chu_edh_corp_hits[b_label]
                    ec_hash = chu_edh_corp_hashes[b_label]
                    for row in roster:
                        oid = row["oracle_id"]
                        if ec_n == 0:
                            st_ec, n_ec, big_n_ec = "fehlt", None, None
                        else:
                            st_ec = "belegt" if ec_n >= MIN_BELEGT_N else "dünn"
                            n_ec, big_n_ec = int(ec_hits.get(oid, 0)), ec_n
                        emit(
                            {
                                "quelle": "edhrec",
                                "commander": commander,
                                "decktyp_angefragt": decktyp_req,
                                "decktyp_gemessen": MEASURED_DECKTYPE_CHU_EDHREC_AUDITED,
                                "bracket": b_label,
                                "oracle_id": oid,
                                "metrik": "edhrec_inclusion",
                                "quellenlink": edh_link,
                                "datenstand": "2026-11-15",
                                "abrufdatum": abrufdatum,
                                "version_oder_hash": ec_hash,
                                "filter": {
                                    "commander": CHULANE_NAME,
                                    "bracket": b_label,
                                    "vollstaendig_100_oracle": True,
                                    "dubletten_entfernt": True,
                                    "hauptplan_kartenbasiert_geprueft": True,
                                    "endloskombo_ausgeschlossen": True,
                                },
                                "einheit": "decks",
                                "n": n_ec,
                                "N": big_n_ec,
                                "bezugsgruppe": (
                                    f"100%-Oracle-resolved deduplicated Chulane EDHREC corpus ({b_label}, card-audited non-combo)"
                                ),
                                "metrikdefinition": (
                                    "Count n/N over 100%-Oracle-resolved deduplicated Chulane EDHREC "
                                    "corpus decklists confirmed on actual card composition as non-combo Ramp/Landfall/CA."
                                ),
                                "nutzungsrechte": RIGHTS_EDHREC,
                                "status": st_ec,
                            }
                        )
                else:
                    for row in roster:
                        emit(
                            {
                                "quelle": "edhrec",
                                "commander": commander,
                                "decktyp_angefragt": decktyp_req,
                                "decktyp_gemessen": decktyp_req,
                                "bracket": b_label,
                                "oracle_id": row["oracle_id"],
                                "metrik": "edhrec_inclusion",
                                "quellenlink": edh_link,
                                "datenstand": "2026-11-17",
                                "abrufdatum": abrufdatum,
                                "version_oder_hash": edh_hash,
                                "filter": {
                                    "commander": TAM_NAME,
                                    "bracket": b_label,
                                    "decktyp_gefiltert": True,
                                    "autorisierter_export_vorhanden": False,
                                },
                                "einheit": "decks",
                                "n": None,
                                "N": None,
                                "bezugsgruppe": None,
                                "metrikdefinition": (
                                    "Archetype-filtered EDHREC TAM Superfriends bracket export not "
                                    "present in repo; automated retrieval prohibited by ToS."
                                ),
                                "nutzungsrechte": RIGHTS_EDHREC,
                                "status": "gesperrt",
                            }
                        )

                # --- 2. Archidekt (strictly 100%-Oracle-resolved, source-ID-deduplicated, card-plan-audited) ---
                arch_decks = tam_arch[b_label] if is_tam else chu_arch[b_label]
                arch_hits = tam_arch_hits[b_label] if is_tam else chu_arch_hits[b_label]
                arch_n = len(arch_decks)
                arch_hash = tam_arch_hash if is_tam else chu_arch_hashes[b_label]
                arch_date = "2026-12-11" if is_tam else "2026-11-15"
                arch_measured = (
                    MEASURED_DECKTYPE_TAM_ARCH_AUDITED
                    if is_tam
                    else MEASURED_DECKTYPE_CHU_ARCH_AUDITED
                )
                arch_filter = (
                    {
                        "commander": TAM_NAME,
                        "bracket": b_label,
                        "vollstaendig_100_oracle": True,
                        "quell_id_dedupliziert": True,
                        "hauptplan_kartenbasiert_geprueft": True,
                        "planeswalker_qty_min_bestaetigt": 15,
                    }
                    if is_tam
                    else {
                        "commander": CHULANE_NAME,
                        "bracket": b_label,
                        "vollstaendig_100_oracle": True,
                        "quell_id_dedupliziert": True,
                        "hauptplan_kartenbasiert_geprueft": True,
                        "endloskombo_ausgeschlossen": True,
                    }
                )

                for row in roster:
                    oid = row["oracle_id"]
                    if arch_n == 0:
                        st_a, n_a, big_n_a = "fehlt", None, None
                    else:
                        st_a = "belegt" if arch_n >= MIN_BELEGT_N else "dünn"
                        n_a, big_n_a = int(arch_hits.get(oid, 0)), arch_n

                    emit(
                        {
                            "quelle": "archidekt",
                            "commander": commander,
                            "decktyp_angefragt": decktyp_req,
                            "decktyp_gemessen": arch_measured,
                            "bracket": b_label,
                            "oracle_id": oid,
                            "metrik": "archidekt_inclusion",
                            "quellenlink": "https://archidekt.com/",
                            "datenstand": arch_date,
                            "abrufdatum": abrufdatum,
                            "version_oder_hash": arch_hash,
                            "filter": arch_filter,
                            "einheit": "decks",
                            "n": n_a,
                            "N": big_n_a,
                            "bezugsgruppe": (
                                f"100%-Oracle-resolved source-ID-deduplicated Archidekt {commander} "
                                f"({arch_measured}, {b_label})"
                            ),
                            "metrikdefinition": (
                                "Count n/N over strictly 100%-Oracle-resolved, singleton-legal, "
                                "source-ID-deduplicated 100-card Archidekt lists confirmed on card composition."
                            ),
                            "nutzungsrechte": RIGHTS_ARCHIDEKT,
                            "status": st_a,
                        }
                    )

                # --- 3. Playgroup.gg (5 strictly separate metrics; filters absent -> fehlt) ---
                pg_url = (
                    "https://playgroup.gg/commanders/4925-tam-the-possibility"
                    if is_tam
                    else "https://playgroup.gg/commanders/2143-chulane-teller-of-tales"
                )
                for row in roster:
                    oid = row["oracle_id"]
                    for m_name, m_unit, m_def in pg_metrics:
                        emit(
                            {
                                "quelle": "playgroup",
                                "commander": commander,
                                "decktyp_angefragt": decktyp_req,
                                "decktyp_gemessen": MEASURED_DECKTYPE_PLAYGROUP_MISSING,
                                "bracket": b_label,
                                "oracle_id": oid,
                                "metrik": m_name,
                                "quellenlink": pg_url,
                                "datenstand": abrufdatum,
                                "abrufdatum": abrufdatum,
                                "version_oder_hash": "playgroup-public-api-v1-2026-12-14",
                                "filter": {
                                    "commander_filter_verfuegbar": False,
                                    "decktyp_filter_verfuegbar": False,
                                    "bracket_filter_verfuegbar": False,
                                    "aus_globalem_atlas_abgeleitet": False,
                                },
                                "einheit": m_unit,
                                "n": None,
                                "N": None,
                                "bezugsgruppe": None,
                                "metrikdefinition": (
                                    f"{m_def} Missing commander, decktype, and bracket filters on "
                                    "Playgroup.gg; reported as gap (fehlt), never derived from global data."
                                ),
                                "nutzungsrechte": RIGHTS_PLAYGROUP,
                                "status": "fehlt",
                            }
                        )

    gaps_sha = _sha256_file(out_gaps_jsonl)
    summary = {
        "abrufdatum": abrufdatum,
        "gaps_jsonl_lines": total_lines,
        "gaps_jsonl_sha256": gaps_sha,
        "rosters": {"tam": len(tam_roster), "chulane": len(chu_roster)},
        "archidekt_cohort_stats": {"tam": tam_arch_stats, "chulane": chu_arch_stats},
        "archidekt_unresolvable_conflicts": {
            "tam": tam_arch_conflicts,
            "chulane": chu_arch_conflicts,
        },
        "edhrec_corpus_chulane_stats": chu_edh_corp_stats,
        "deck_plan_audit": {
            "tam_archidekt": tam_arch_audit,
            "chulane_archidekt": chu_arch_audit,
            "chulane_edhrec_corpus": chu_edh_corp_audit,
        },
        "edhrec_broad_denominators": {"tam": tam_edh_denoms, "chulane": chu_edh_denoms},
        "finder_candidates_separated": finder_candidates,
        "coverage_by_group": {
            k: dict(sorted(v.items())) for k, v in sorted(summary_counts.items())
        },
    }
    out_summary_json.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    out_cooccurrence_json.write_text(
        json.dumps(cooccurrence, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oracle-jsonl", type=Path, required=True)
    parser.add_argument("--out-gaps", type=Path, required=True)
    parser.add_argument("--out-summary", type=Path, required=True)
    parser.add_argument("--out-cooccurrence", type=Path, required=True)
    parser.add_argument("--abrufdatum", default="2026-12-14")
    args = parser.parse_args()
    summary = build_gaps_and_summaries(
        oracle_jsonl=args.oracle_jsonl,
        out_gaps_jsonl=args.out_gaps,
        out_summary_json=args.out_summary,
        out_cooccurrence_json=args.out_cooccurrence,
        abrufdatum=args.abrufdatum,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
