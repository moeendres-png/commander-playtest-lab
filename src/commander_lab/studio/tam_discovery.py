"""Read-only TAM discovery over the existing local Oracle and evidence stores."""

from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, NotRequired, TypedDict, get_args

from . import catalog, tam_abilities
from . import tam_decision as decision
from . import tam_evidence_order as evidence_order
from . import tam_evidence_projection as projection
from . import tam_finder_evidence as evidence
from . import tam_walker_fit as walker_fit
from .tam_import import OBSERVED_THEME_DATA_CLASS
from .tam_shortlist import ShortlistRefused
from .tam_shortlist import VariantView as Scope

Group = Literal["planeswalkers", "lands", "support", "catalog"]
Role = Literal[
    "fixing",
    "conditional_fixing",
    "restricted_fixing",
    "red_mana",
    "colorless_mana",
    "protection",
    "recovery",
    "card_advantage",
    "card_selection",
    "board_control",
    "interaction",
    "counters",
    "finisher",
]
Job = Literal[
    "walker_cast_only",
    "legendary_cast_only",
    "tam_symbol",
    "conditional_symbol",
    "delayed_fixing",
    "self_combat",
    "team_combat",
    "blocker_now",
    "blocker_later",
    "wipe_response",
    "grave_rebuild",
    "opponent_turns",
    "board_density",
]
JOBS: tuple[Job, ...] = get_args(Job)
Facet = Role | Job | Literal["all", "guide", "multiplayer", "studied"]
_ROLES: tuple[Role, ...] = (
    "fixing",
    "conditional_fixing",
    "restricted_fixing",
    "red_mana",
    "colorless_mana",
    "protection",
    "recovery",
    "card_advantage",
    "card_selection",
    "board_control",
    "interaction",
    "counters",
    "finisher",
)
Sort = Literal["name_asc", "name_desc", "guide_first", "evidence_first"]
Ownership = Literal["owned", "not_owned", "unknown"]
Relationship = Literal["recommended_for_role", "discussed", "listed_in_example"]
_GuideOrderRelationship = Literal[
    "recommended", "conditional", "discussed", "mention", "listed_in_example"
]
_GUIDE_ORDER_RELATIONSHIPS = (
    "recommended",
    "conditional",
    "discussed",
    "mention",
    "listed_in_example",
)
PAGE_SIZE = 20
SCAN_LIMIT = 2048
MAX_QUERY = 120
# The catalogue lacks all_parts. Known source-name/type witnesses, not a
# guess that every costless meld card is a result. Sources: Wizards' Eldritch
# Moon and The Brothers' War Release Notes.
_COSTLESS_MELD_LAND_FRONTS = frozenset({"Argoth, Sanctum of Nature", "Hanweir Battlements"})
_COMBINED_MELD_NAMES = frozenset(
    {
        "Brisela, Voice of Nightmares",
        "Chittering Host",
        "Hanweir, the Writhing Township",
        "Mishra, Lost to Phyrexia",
        "Ragnarok, Divine Deliverance",
        "Titania, Gaea Incarnate",
        "Urza, Planeswalker",
    }
)
MAX_GUIDES = 64
MAX_TEXT = 8192

_PLANESWALKER = re.compile(r"\bPlaneswalker\b")
_LAND = re.compile(r"\bLand\b")
_SUPPORT = re.compile(r"\bplaneswalkers?\b|\bproliferate\b", re.I)
_OPPONENTS = re.compile(
    r"\b(?:each opponent|number of opponents|any player['\u2019]s turn)\b", re.I
)
_ANY_COLOR = re.compile(r"add\b[^\n.]{0,55}\bany (?:one )?color\b", re.I)
_MANA_RESTRICTION = re.compile(r"\bspend (?:this|that) mana only\b", re.I)
_MANA_TAP_PREFIX = re.compile(r"^(?:(\{[1-9][0-9]?\}), )?\{T\}: Add ")
_TAP_ANY_COLOR = re.compile(r"\{T\}: Add (?:one|two|three) mana of any (?:one )?color\.", re.I)
_TAP_CHOSEN_COLOR = re.compile(r"\{T\}: Add (?:one|two|three) mana of the chosen color\.", re.I)
_TAP_PRINTED_COLORS = re.compile(r"\{T\}: Add \{[WUBRG]\}(?:(?:, |,? or )\{[WUBRG]\})*\.")
_COLOR_TOKEN = re.compile(r"\{([WUBRG])\}")
_RESTRICTED_ORACLE_FACETS: tuple[Role, ...] = (
    "conditional_fixing",
    "restricted_fixing",
    "colorless_mana",
)
_TAPPED = re.compile(r"\benters(?: the battlefield)? tapped\b", re.I)
_COLORS = "WUBRG"

# These are type prefilters, not classifications. The card parser below checks its own faces.
_GROUP_SQL = {
    "planeswalkers": "sc.type_line GLOB '*Planeswalker*'",
    "lands": "sc.type_line GLOB '*Land*'",
    "catalog": "1",  # explicit catalogue browser; independent of TAM roles
    "support": (
        "(sc.oracle_text LIKE '%planeswalker%' OR sc.oracle_text LIKE '%proliferate%' "
        "OR sc.oracle_id IN ({guides}))"
    ),
}
_LEGAL = (
    "sc.commander_legality = 'legal' AND typeof(sc.name) = 'text' AND length(sc.name) BETWEEN 1 AND 256 "
    "AND length(sc.type_line) BETWEEN 1 AND 256 AND length(sc.oracle_text) <= ?"
)


def _catalog_select(db: sqlite3.Connection) -> str:
    # Read-only callers can open v22 files that predate this optional import data.
    has_paper = db.execute(
        "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'scryfall_card_paper'"
    ).fetchone()
    paper = "p.in_paper" if has_paper else "NULL"
    join = (
        " LEFT JOIN scryfall_card_paper p ON p.oracle_id = sc.oracle_id AND p.source_id = sc.source_id"
        if has_paper
        else ""
    )
    return (
        "SELECT sc.oracle_id, sc.name, sc.type_line, sc.oracle_text, sc.mana_cost, "
        f"sc.produced_mana, s.snapshot_date, sc.layout, {paper} FROM scryfall_card sc "
        "LEFT JOIN source s ON s.source_id = sc.source_id" + join
    )


@dataclass(frozen=True, slots=True)
class _GuideOrderObservation:
    oracle_id: str
    citation_url: str
    source_label: str
    locator: str
    observed_on: date
    relationship: _GuideOrderRelationship


@dataclass(frozen=True, slots=True)
class GuideNote:
    oracle_id: str
    name: str
    role: str
    note_en: str
    note_de: str
    source_title: str
    source_url: str
    source_date: str
    scope_en: str
    scope_de: str
    relationship: Relationship = "discussed"
    mechanics_title: str = ""
    mechanics_url: str = ""
    transfer_en: str = ""
    transfer_de: str = ""
    roles: tuple[Role, ...] = ()
    pick_roles: tuple[Role, ...] = ()
    why_en: str = ""
    why_de: str = ""
    order_observations: tuple[_GuideOrderObservation, ...] = ()
    jobs: tuple[Job, ...] = ()


class GuideRecommendation(TypedDict):
    roles: list[Role]
    why_en: str
    why_de: str


class GuideRecord(TypedDict):
    jobs: list[Job]
    role: str
    roles: list[Role]
    recommendation: GuideRecommendation | None
    note_en: str
    note_de: str
    source_title: str
    source_url: str
    source_date: str
    scope_en: str
    scope_de: str
    relationship: Relationship
    mechanics_title: str
    mechanics_url: str
    transfer_en: str
    transfer_de: str


GuideIndex = dict[tuple[str, str], list[GuideRecord]]


class CardSummary(TypedDict):
    oracle_id: str
    name: str
    groups: list[Group]
    type_line: str
    mana_cost: str
    catalog_date: str | None
    paper: Literal["verified", "unknown"]
    facts: list[str]
    produced_colors: list[str]
    guide_notes: list[GuideRecord]
    guide_roles: list[Role]
    oracle_roles: list[Role]
    decision: decision.Decision


class EvidenceView(TypedDict):
    available: bool
    winning_bracket: int | None
    winning_source: str | None
    guide_recommended: bool
    guide_conflict: bool
    cohorts: list[dict[str, object]]
    guides: list[dict[str, object]]


class ListingRow(CardSummary):
    ownership: Ownership
    sample: evidence.Inclusion | None
    evidence: EvidenceView | None


class GuideTipSource(TypedDict):
    title: str
    url: str


class GuideTip(TypedDict):
    title_en: str
    title_de: str
    advice_en: str
    advice_de: str
    sources: list[GuideTipSource]


class Listing(TypedDict):
    rows: list[ListingRow]
    next_offset: int | None
    limited: bool
    tips: NotRequired[list[GuideTip]]
    fit_shortlist: NotRequired[list[walker_fit.FitLink]]
    evidence_order: NotRequired[
        Literal["attributed_guide_only", "evidence_first", "evidence_unavailable"]
    ]


class Detail(CardSummary):
    walker_fit: NotRequired[walker_fit.WalkerFit | None]
    evidence: EvidenceView | None
    oracle_text: str
    ownership: Ownership
    inclusion: list[evidence.Inclusion]
    limited: bool


def _public_guides(records: Sequence[GuideNote]) -> GuideIndex:
    by_card: GuideIndex = {}
    for item in records[:MAX_GUIDES]:
        if not evidence._ORACLE_ID.fullmatch(item.oracle_id):
            continue
        try:
            dated = date.fromisoformat(item.source_date).isoformat() == item.source_date
        except ValueError:
            continue
        if not dated or not evidence._https(item.source_url):
            continue
        if not all(
            text.strip() for text in (item.note_en, item.note_de, item.scope_en, item.scope_de)
        ):
            continue
        roles = list(dict.fromkeys(role for role in item.roles if role in _ROLES))
        recommendation: GuideRecommendation | None = None
        if item.relationship == "recommended_for_role":
            if not (
                item.pick_roles
                and all(role in roles for role in item.pick_roles)
                and item.why_en.strip()
                and item.why_de.strip()
            ):
                continue
            recommendation = {
                "roles": list(dict.fromkeys(item.pick_roles)),
                "why_en": item.why_en,
                "why_de": item.why_de,
            }
        value: GuideRecord = {
            "jobs": [
                job for job in JOBS if job in item.jobs and evidence._https(item.mechanics_url)
            ],
            "role": item.role,
            "roles": roles,
            "recommendation": recommendation,
            "note_en": item.note_en,
            "note_de": item.note_de,
            "source_title": item.source_title,
            "source_url": item.source_url,
            "source_date": item.source_date,
            "scope_en": item.scope_en,
            "scope_de": item.scope_de,
            "relationship": item.relationship,
            "mechanics_title": item.mechanics_title if evidence._https(item.mechanics_url) else "",
            "mechanics_url": item.mechanics_url if evidence._https(item.mechanics_url) else "",
            "transfer_en": item.transfer_en,
            "transfer_de": item.transfer_de,
        }
        by_card.setdefault((item.oracle_id, item.name), []).append(value)
    return by_card


_BASIC_LAND_COLORS = {
    "Plains": "W",
    "Island": "U",
    "Swamp": "B",
    "Mountain": "R",
    "Forest": "G",
}
_MANA_ABILITY = re.compile(r"(?P<cost>\{[^}]+\}(?:, [^:\n]{0,40}?)?): Add (?P<gain>[^\n]+)")
_MANA_TRIGGER = re.compile(r"\badd (?:one|two|three) mana of any (?:one )?color\b", re.I)
_CAST_SUBSTITUTION = re.compile(
    r"spend mana as though it were mana of any color to cast (?P<what>[^.]+) spells",
    re.I,
)
_ANY_SUBSTITUTION = re.compile(
    r"spend mana as though it were mana of any color\.?\s*$", re.I | re.M
)
_TYPE_CHANGE = re.compile(r"\b(?:is|are) every basic land type\b", re.I)
# Colour change of other permanents only: a permanent/plural subject
# ("Each nonland permanent you control is all colors", Leyline of the
# Guildpact). A card that merely is all colours itself (Transguild
# Courier, Sphinx of the Guildpact, Fallaji Wayfarer) changes nothing.
_COLOR_CHANGE = re.compile(
    r"\b(?:permanents?|creatures?|lands?|artifacts?|enchantments?|"
    r"planeswalkers?|tokens?)\b[^.\n]*\b(?:is|are) all colors\b",
    re.I,
)
_REMINDER = re.compile(r"\([^()]*\)")


def _strip_reminder(text: str) -> str:
    """Drop parenthetical reminder text; it is never rules text.

    Treasure-token definitions (Big Score, Brass's Bounty) and cost
    explanations (Trinisphere's "Additional mana ...") live in
    reminders and must not become permanent fixing or amplification.
    """
    previous = None
    while previous != text:
        previous = text
        text = _REMINDER.sub("", text)
    return text


# Amplification proves no colour alone, whoever receives the extra
# mana: Heartbeat of Spring is symmetric ("that player adds ..."),
# Glittering Frost pays the enchanted land's controller, Mana
# Reflection doubles the owner's tap. All stay amplification, never
# owner fixing evidence.
_AMPLIFICATION = re.compile(
    r"\badds? an additional\b|\b(?:twice|three times) as much\b[^.]*\bmana\b"
    r"|\badditional mana\b"
    r"|\badds? one mana of any type that (?:land|permanent) produced\b",
    re.I,
)
# Single basic-land-type change: Urborg, Tomb of Yawgmoth ("Each land
# is a Swamp ..."), Yavimaya, Cradle of Growth ("... is a Forest ..."),
# Blood Moon ("Nonbasic lands are Mountains"). Conditional checks
# ("If that land is a Mountain, ...") and existence statements
# ("there is a Mountain") are filtered at the match site.
_SINGLE_TYPE_CHANGE = re.compile(
    r"\b(?:is|are) (?:a |an )?(Plains|Island|Swamp|Mountain|Forest)s?\b"
)
# Textual activation cost without mana symbols, e.g. Relic of Legends:
# "Tap an untapped legendary creature you control: Add one mana ...".
_TEXT_COST_ABILITY = re.compile(r"^(?P<cost>[^:\n]{1,80}?): Add (?P<gain>[^\n]+)")
_CONDITION = re.compile(
    r"\bactivate (?:this ability )?only (?:if|as|during)\b|\bonly if you control\b",
    re.I,
)


def _restriction_target(scope: str) -> decision.Restriction:
    """Exact spending target; never widened to a generic cast permission."""
    text = scope.casefold()
    if "planeswalker" in text:
        return "planeswalker"
    if "legendary" in text:
        return "legendary"
    return "other_spell"


def _mana_modes(
    names: Sequence[str], kinds: Sequence[str], faces: Sequence[str]
) -> list[decision.ManaMode]:
    """Parse mana abilities into purpose-specific modes, conservatively.

    ``kinds`` are the full per-face type lines (subtypes included, so a
    basic Forest is recognised in the production path). Catalogue
    ``produced_mana`` lists possible colours only; it says nothing
    about cost, timing or spending permission, so it never proves a
    purpose here. Each printed ability becomes one mode with its own
    colours, qualifier, exact spending restriction and face; colours
    that depend on the board stay empty (conditional), never WUBRG.
    Anything unparsed stays unknown.
    """
    modes: list[decision.ManaMode] = []

    def add(
        kind: decision.ModeKind,
        colors: list[str],
        face: str,
        restriction: decision.Restriction | None = None,
        amount: int | None = None,
    ) -> None:
        mode: decision.ManaMode = {
            "kind": kind,
            "colors": colors,
            "restriction": restriction,
            "face": face,
        }
        if amount is not None:
            mode["amount"] = amount
        modes.append(mode)

    for name, kind, printed in zip(names, kinds, faces, strict=True):
        # Reminder text is stripped for the keyword-style detections
        # below (Trinisphere's "Additional mana ..." is no
        # amplification); the line parser keeps the printed text, so
        # land-type reminder production and printed conditions such as
        # "(Activate only as an instant.)" keep their meaning there.
        rules = _strip_reminder(printed)
        subtypes = kind.partition("—")[2].split()
        for subtype in subtypes:
            if subtype in _BASIC_LAND_COLORS and "Land" in kind.split("—")[0].split():
                add("free", [_BASIC_LAND_COLORS[subtype]], name)
        if _TYPE_CHANGE.search(rules):
            # Dryad of the Ilysian Grove / Leyline of the Guildpact
            # ("are every basic land type"), Nylea's Presence
            # ("Enchanted land is ...") and Overlord of the Hauntwoods
            # (Everywhere token "that is ..."): the affected land can
            # tap for any colour -- board-dependent, not own production.
            add("type_change", list(_COLORS), name)
        for single in _SINGLE_TYPE_CHANGE.finditer(rules):
            sentence_start = max(
                rules.rfind(".", 0, single.start()), rules.rfind("\n", 0, single.start())
            )
            prefix = rules[sentence_start + 1 : single.start()]
            if re.search(r"\bif\b|\bthere\s*$", prefix, re.I):
                continue  # "If that land is a Mountain, ..." is a check
            # Lush Growth lists several types ("is a Mountain, Forest,
            # and Plains"); collect the types named in this clause.
            clause = rules[single.start() :].split(".", 1)[0].split("\n", 1)[0]
            colors = [
                _BASIC_LAND_COLORS[land]
                for land in _BASIC_LAND_COLORS
                if re.search(rf"\b{land}s?\b", clause)
            ]
            add(
                "type_change",
                [c for c in _COLORS if c in colors],
                name,
            )
        color_change = _COLOR_CHANGE.search(rules)
        if color_change and not re.search(r"\bthis\s*$", rules[: color_change.start()], re.I):
            # Leyline of the Guildpact: permanents become all colours
            # (matters for colour-counting sources); produces nothing.
            # "This creature is all colors" is the card itself, excluded
            # above; a bare "<name> is all colors" never matches.
            add("color_change", [], name)
        if _AMPLIFICATION.search(rules):
            add("amplification", [], name)
        substitution = _CAST_SUBSTITUTION.search(rules)
        if not substitution and _ANY_SUBSTITUTION.search(rules):
            # Chromatic Orrery: unrestricted payment substitution,
            # separate from its colourless production.
            add("substitution", list(_COLORS), name, None)
        if substitution:
            # Casting substitution (Oath of Nissa) is not mana production
            # and keeps its exact target spell class.
            add(
                "substitution",
                list(_COLORS),
                name,
                _restriction_target(substitution.group("what")),
            )
        chosen_on_entry = re.search(
            rf"\bas (?:it|this land|{re.escape(name)}) enters(?: the battlefield)?, choose a color\.",
            printed,
            re.I,
        )
        for raw_line in printed.splitlines():
            line = raw_line.strip().strip("()")
            if _MANA_RESTRICTION.match(line) and modes and modes[-1]["face"] == name:
                # Detached spending sentence: it restricts the mode above
                # with its exact target; cost/condition qualifiers of that
                # mode are preserved, not overwritten.
                previous = modes[-1]
                if previous["kind"] == "free":
                    previous["kind"] = "cast_only"
                previous["restriction"] = _restriction_target(line)
                continue
            ability = _MANA_ABILITY.search(line) or _TEXT_COST_ABILITY.search(line)
            if not ability:
                trigger = _MANA_TRIGGER.search(line)
                if trigger and ":" not in line.split("Add")[0]:
                    # Triggered production is never proven free; the
                    # printed "any color" is kept conditional, and a
                    # qualifier after it makes the colours board-bound.
                    tail = line[trigger.end() :]
                    add(
                        "conditional",
                        [] if re.match(r"\s+(among|that|in)\b", tail, re.I) else list(_COLORS),
                        name,
                    )
                continue
            cost, gain = ability.group("cost"), ability.group("gain")
            # A quoted mana ability is granted to other permanents (or
            # defines a token/reminder), never this card's own
            # production: Cryptolith Rite / Joiner Adept give creatures
            # or lands "{T}: Add one mana of any color." Whether any
            # permanent can use it depends on the board, so it stays
            # conditional, never proven free.
            # The head before ": Add" also covers textual costs inside
            # quotes (Basal Sliver: All Slivers have "Sacrifice this
            # permanent: Add {B}{B}.").
            head = line[: line.index(": Add")]
            granted = '"' in head
            if granted and head.count("(") > head.count(")"):
                # Quoted ability inside reminder text defines a token
                # (Treasure in Big Score / Brass's Bounty): a one-shot
                # token is no permanent granted fixing, and reminder
                # text is never rules text.
                continue
            if (
                granted
                and re.search(r"\bopponents?\s+controls?\b|\bopponents?'", head, re.I)
                and not re.search(r"\byou control\b", head, re.I)
            ):
                # Alpine Moon grants the ability to opponents' lands:
                # that is no fixing evidence for the owner.
                continue
            # Colours come from the first gain sentence only: a
            # follow-up "instead add ..." clause is conditional
            # production, never part of the base mode (Gemstone
            # Caverns adds {C}, and one mana of any color only with a
            # luck counter; River of Tears adds {U}, {B} only after a
            # land drop). Reminder text produces nothing.
            gain_rules = _strip_reminder(gain)
            if gain_rules.count("(") > gain_rules.count(")"):
                # The line parser strips outer parentheses, which can
                # leave a reminder unclosed (Deranged Assistant's
                # "(Activate only as an instant. ...)"); reminder text
                # is never a condition.
                gain_rules = gain_rules.split("(", 1)[0]
            first_sentence = gain_rules.split(".", 1)[0]
            gain_text = first_sentence.casefold()
            board_bound = bool(
                re.search(
                    r"any (?:one )?color (?:among|that)\b|for each color among|"
                    r"color among (?:legendary )?permanents|"
                    r"any color in your commander's color identity",
                    gain_text,
                )
            )
            if board_bound:
                # Plaza of Heroes / Bloom Tender / Exotic Orchard /
                # Command Tower: colours depend on the board or the
                # commander, never proven WUBRG from the text alone.
                colors = []
                chosen = False
            elif "any combination of colors" in gain_text or _ANY_COLOR.search(
                "Add " + first_sentence
            ):
                colors = list(_COLORS)
                chosen = False
            elif "chosen color" in gain_text:
                colors = list(_COLORS)
                chosen = bool(chosen_on_entry)
                if not chosen:
                    add("conditional", [], name)
                    continue
            elif "different colors" in gain_text:
                # Interplanar Beacon: two mana of different colours.
                colors = list(_COLORS)
                chosen = False
            else:
                colors = [c for c in _COLORS if "{" + c + "}" in first_sentence]
                chosen = False
            restriction_match = _MANA_RESTRICTION.search(gain_rules)
            restriction = (
                _restriction_target(gain_rules[restriction_match.start() :])
                if restriction_match
                else None
            )
            instead = re.search(r"\binstead add ([^.]+)", gain_rules, re.I) or re.search(
                r"\badd ([^.]*?) instead\b", gain_rules, re.I
            )
            if instead and not granted:
                # Conditional replacement production (Gemstone Caverns'
                # luck counter, River of Tears' land drop): visible as
                # its own conditional mode, never merged into the base
                # mode's proven colours.
                instead_text = instead.group(1)
                instead_colors = (
                    list(_COLORS)
                    if "any color" in instead_text.casefold()
                    or "any combination of colors" in instead_text.casefold()
                    else [c for c in _COLORS if "{" + c + "}" in instead_text]
                )
                if instead_colors:
                    add("conditional", instead_colors, name, restriction)
            if not colors and not board_bound:
                # Colourless mana pays no coloured symbol, but it is
                # real production and stays visible with its literal
                # amount (Chromatic Orrery: {T}: Add {C}{C}{C}{C}{C}).
                # Granted colourless abilities stay granted (empty
                # colours), never own production.
                if granted:
                    add("granted", [], name, restriction)
                elif "{C}" in first_sentence:
                    # The literal amount is only what the first gain
                    # sentence produces: reminder text ("({C} represents
                    # colorless mana.)", Corrupted Crossroads) and
                    # follow-up sentences (Cultivator Drone's spending
                    # restriction mentioning {C}) produce nothing. A
                    # "for each" amount is board-bound, never a literal
                    # (Cloudpost), and an "Activate only ..." clause
                    # makes the production conditional (Temple of the
                    # False God), never plain colourless.
                    variable = "for each" in first_sentence.casefold()
                    amount = None if variable else first_sentence.count("{C}")
                    mode_kind: decision.ModeKind = (
                        "conditional"
                        if _CONDITION.search(gain_rules) or _CONDITION.search(cost)
                        else "colorless"
                    )
                    add(mode_kind, [], name, restriction, amount=amount)
                continue
            if granted:
                # Granted to other permanents (Cryptolith Rite, Joiner
                # Adept, Wrenn and Realmbreaker, Jiang Yanggu, Chromatic
                # Lantern, The World Tree above six lands): never this
                # card's own production, board-dependent by definition.
                add("granted", [] if board_bound else colors, name, restriction)
            elif board_bound:
                add("conditional", [], name, restriction)
            elif _CONDITION.search(gain_rules) or _CONDITION.search(cost):
                add("conditional", colors, name, restriction)
            elif chosen:
                add("chosen_on_entry", colors, name, restriction)
            elif cost.strip() == "{T}":
                add("cast_only" if restriction else "free", colors, name, restriction)
            elif "{T}" in cost and re.search(r"\{[0-9WUBRGCX]\}", cost.replace("{T}", "")):
                add("paid", colors, name, restriction)
            else:
                # Sacrifice/other costs and unparsed shapes stay conditional.
                add("conditional", colors, name, restriction)
    # Dedupe identical modes, keep first-seen order.
    seen: set[tuple[str, tuple[str, ...], str | None, str | None, int | None]] = set()
    unique: list[decision.ManaMode] = []
    for mode in modes:
        key = (
            mode["kind"],
            tuple(mode["colors"]),
            mode.get("restriction"),
            mode.get("face"),
            mode.get("amount"),
        )
        if key not in seen:
            seen.add(key)
            unique.append(mode)
    return unique


def _mixed_mana_roles(
    land_faces: Sequence[tuple[str, str]],
) -> tuple[set[Role], set[str], list[str]]:
    """Recognize independent simple tap and literal payment paragraphs."""
    roles: set[Role] = set()
    free_colours: set[str] = set()
    facts: set[str] = set()
    for name, printed in land_faces:
        lines = [line.strip() for line in printed.splitlines()]
        restricted_lines = [line for line in lines if _MANA_RESTRICTION.search(line)]
        if not restricted_lines:
            continue
        # A detached spending sentence may belong to a prior mana paragraph.
        # Do not speculate about any independent mode for that face.
        if any(not _MANA_TAP_PREFIX.match(line) for line in restricted_lines):
            continue
        chosen_on_entry = re.search(
            rf"\bas (?:it|this land|{re.escape(name)}) enters(?: the battlefield)?, choose a color\.",
            printed,
            re.I,
        )
        face_colours: set[str] = set()
        for line in lines:
            restriction = _MANA_RESTRICTION.search(line)
            gain = line[: restriction.start()].strip() if restriction else line
            prefix = _MANA_TAP_PREFIX.match(gain)
            if not prefix:
                continue
            paid = prefix.group(1) is not None
            # Normalize only the explicitly recognized literal generic payment;
            # a variable, other cost, or additional clause is unclassified.
            action = "{T}: Add " + gain[prefix.end() :]
            any_colour = bool(_TAP_ANY_COLOR.fullmatch(action))
            chosen = bool(chosen_on_entry and _TAP_CHOSEN_COLOR.fullmatch(action))
            fixed = _COLOR_TOKEN.findall(action) if _TAP_PRINTED_COLORS.fullmatch(action) else []
            if restriction:
                if any_colour or chosen or len(set(fixed)) > 1:
                    roles.add("restricted_fixing")
                    facts.add("restricted_colored_mana")
            elif chosen or (paid and (any_colour or len(set(fixed)) > 1)):
                roles.update(("fixing", "conditional_fixing"))
                if chosen:
                    facts.add("chosen_color_on_entry")
                if paid:
                    facts.add("paid_color_fixing")
            elif not paid:
                if any_colour:
                    face_colours.update(_COLORS)
                elif fixed:
                    face_colours.update(fixed)
                elif action == "{T}: Add {C}.":
                    roles.add("colorless_mana")
        if len(face_colours) > 1:
            roles.add("fixing")
        free_colours.update(face_colours)
    return roles, free_colours, sorted(facts)


def _combined_meld(oracle_id: object, name: object, layout: object, cost: object) -> bool:
    return tam_abilities._known_walker_meld_result(oracle_id, layout, cost) or (
        layout == "meld" and isinstance(name, str) and name in _COMBINED_MELD_NAMES
    )


def _meld_has_deck_front(name: str, kind: str, layout: str, cost: object) -> bool:
    if layout != "meld" or (isinstance(cost, str) and cost.strip()):
        return True
    return (
        name in _COSTLESS_MELD_LAND_FRONTS
        and " // " not in kind
        and _LAND.search(kind.partition("—")[0]) is not None
    )


def _catalog_faces(
    row: tuple[object, ...],
) -> tuple[str, str, str, str, list[str], list[str], list[str]] | None:
    oracle_id, name, kind, printed, cost, _, _, layout, _ = row
    if (
        not isinstance(layout, str)
        or layout in catalog._SKIPPED_LAYOUTS
        or _combined_meld(oracle_id, name, layout, cost)
    ):
        return None
    if not (
        isinstance(oracle_id, str)
        and evidence._ORACLE_ID.fullmatch(oracle_id)
        and isinstance(name, str)
        and isinstance(kind, str)
        and isinstance(printed, str)
        and "\0" not in name + kind + printed
    ):
        return None
    if not _meld_has_deck_front(name, kind, layout, cost):
        return None  # No positive independent-front evidence in this catalogue.
    kinds = [part.partition("—")[0] for part in kind.split(" // ")]
    names = name.split(" // ")
    faces = printed.split("\n//\n")
    if (
        len(kinds) != len(names)
        or len(kinds) != len(faces)
        or any(not item.strip() for item in (*names, *kinds))
        or (layout in (*tam_abilities._FACE_LAYOUTS, "prepare") and len(names) != 2)
    ):
        return None
    return oracle_id, name, kind, printed, names, kinds, faces


def _basis(
    row: tuple[object, ...], guides: GuideIndex, *, include_catalog: bool = False
) -> tuple[CardSummary, str] | None:
    _, _, _, _, cost, mana, snap, layout, paper = row
    card_faces = _catalog_faces(row)
    if card_faces is None:
        return None
    oracle_id, name, kind, printed, names, kinds, faces = card_faces
    land_faces = [
        (face, text)
        for face, face_kind, text in zip(names, kinds, faces, strict=True)
        if _LAND.search(face_kind)
    ]
    walker = any(_PLANESWALKER.search(face) for face in kinds)
    notes = guides.get((oracle_id, name), [])
    groups: list[Group] = []
    if walker:
        groups.append("planeswalkers")
    if land_faces:
        groups.append("lands")
    if not walker and not land_faces and (notes or _SUPPORT.search(printed)):
        groups.append("support")
    if not groups and not (include_catalog and layout):
        return None
    # Scryfall's produced_mana can cover restricted modes. Its letters are not a
    # timely colour source or an assurance that all colours are always available.
    colours = [
        colour for colour in _COLORS if len(kinds) == 1 and isinstance(mana, str) and colour in mana
    ]
    facts: list[str] = []
    mana_restricted = land_faces and _MANA_RESTRICTION.search(printed)
    oracle_roles: set[Role] = set()
    if mana_restricted:
        oracle_roles, free_colours, proved_facts = _mixed_mana_roles(land_faces)
        # Possible colours in the catalogue can include a restricted or paid
        # mode or every entry choice. Those are not free colour options now.
        colours = [c for c in _COLORS if len(kinds) == 1 and c in free_colours]
        facts.extend(proved_facts)
        if len(colours) > 1:
            facts.append("fixing")
    # Full per-face type lines (subtypes included) for mana parsing;
    # `kinds` above is subtype-stripped for group classification only.
    modes = _mana_modes(names, tuple(kind.split(" // ")), faces)
    # Only an unrestricted, unpaid, unconditional multicolour mode is
    # fixing; possible colours of a paid/conditional/restricted mode
    # (catalogue produced_mana) prove nothing.
    if "fixing" not in facts and any(
        mode["kind"] == "free" and len(mode["colors"]) > 1 for mode in modes
    ):
        facts.append("fixing")
    if any(
        _TAPPED.search(line) and line.casefold().startswith((face.casefold() + " ", "this land "))
        for face, text in land_faces
        for line in text.splitlines()
    ):
        facts.append("tapped_text")
    if _OPPONENTS.search(printed):
        facts.append("opponents_text")
    summary: CardSummary = {
        "oracle_id": oracle_id,
        "name": name,
        "groups": groups,
        "type_line": kind,
        "mana_cost": cost if isinstance(cost, str) else "",
        "catalog_date": evidence._date(snap),
        "paper": "verified" if paper == 1 else "unknown",
        "facts": facts,
        "produced_colors": colours if land_faces else [],
        "guide_notes": notes,
        "guide_roles": list(dict.fromkeys(role for note in notes for role in note["roles"])),
        "oracle_roles": [role for role in _ROLES if role in oracle_roles],
        "decision": decision.decision_projection(
            type_line=kind,
            modes=modes,
            guide_roles=list(dict.fromkeys(role for note in notes for role in note["roles"])),
            jobs=list(dict.fromkeys(job for note in notes for job in note["jobs"])),
        ),
    }
    return summary, printed


def _guide_priority_ids(
    tam_id: str, records: Sequence[GuideNote], guides: GuideIndex
) -> tuple[str, ...]:
    # Only recommendations actually shown in this view can promote a row. Do not
    # infer bracket prevalence from an author's example lists, cohort names, or
    # filtered EDHREC views. Current stores do not prove exact list revision/rights.
    eligible = {
        key
        for key, notes in guides.items()
        if any(note["recommendation"] is not None for note in notes)
    }
    # A citation has one vote, regardless of how often the same URL/locator
    # appears. A different relation at the same citation cancels a positive.
    labels: dict[tuple[str, str, str], set[_GuideOrderRelationship]] = defaultdict(set)
    for record in records[:MAX_GUIDES]:
        if record.oracle_id == tam_id or (record.oracle_id, record.name) not in eligible:
            continue
        for observation in record.order_observations:
            if (
                observation.oracle_id != record.oracle_id
                or type(observation.observed_on) is not date
                or observation.relationship not in _GUIDE_ORDER_RELATIONSHIPS
                or not all(
                    isinstance(value, str) and value.strip() and len(value) <= 512
                    for value in (
                        observation.citation_url,
                        observation.source_label,
                        observation.locator,
                    )
                )
            ):
                continue
            labels[
                (record.oracle_id, observation.citation_url.strip(), observation.locator.strip())
            ].add(observation.relationship)
    return tuple(
        sorted(
            {
                oracle_id
                for (oracle_id, _, _), labels_at_source in labels.items()
                if labels_at_source == {"recommended"}
            }
        )
    )


def _evidence_view(ordering: evidence_order.Ordering, available: bool) -> EvidenceView:
    cohorts: list[dict[str, object]] = []
    for result in ordering.brackets:
        for row in (result.selected, *result.alternatives):
            if row is None:
                continue
            conflict = result.reason == "conflict"
            attested = row.attested and not conflict
            reason = (
                ("conflict_alternative" if row is not result.selected else "conflict")
                if conflict
                else (
                    "unattested"
                    if not row.attested
                    else result.reason
                    if row is result.selected
                    else "alternative"
                )
            )
            cohorts.append(
                {
                    "source": row.source,
                    "bracket": row.bracket,
                    "n": row.n if attested else None,
                    "total": row.total if attested else None,
                    "status": row.status if attested or row.status == "conflict" else "unknown",
                    "selected": row is result.selected,
                    "reason": reason,
                    "attested": attested,
                    "snapshot_date": row.snapshot_date if attested else None,
                    "snapshot_ref": row.source_ref if attested else None,
                    "classification": row.classification,
                    "nominal_rows": row.nominal_rows,
                }
            )
    return {
        "available": available,
        "winning_bracket": ordering.winning_bracket,
        "winning_source": ordering.winning_source,
        "guide_recommended": ordering.guide_recommended,
        "guide_conflict": ordering.guide_conflict,
        "cohorts": cohorts,
        "guides": [
            {
                "source": relation.source,
                "url": relation.url,
                "kind": relation.kind,
                "bracket_reported": relation.bracket_reported,
                "role": relation.role,
                "condition": relation.condition,
                "retrieved_at": relation.retrieved_at,
                "snapshot_ref": relation.source_ref,
            }
            for relation in ordering.guide_relations
        ],
    }


def project_evidence(db: sqlite3.Connection, oracle_id: str) -> EvidenceView | None:
    """Project bracket and guide evidence inside an already authorized snapshot."""
    row = db.execute("SELECT name FROM scryfall_card WHERE oracle_id = ?", (oracle_id,)).fetchone()
    if row is None or not isinstance(row[0], str):
        return None
    orderings, available = projection.ordering_for(db, {oracle_id: row[0]})
    view = _evidence_view(orderings[oracle_id], available)
    return view if view["cohorts"] or view["guides"] else None


def _catalog_identity_agrees(
    db: sqlite3.Connection, oracle_id: str, name: str, *, exact: bool = False
) -> bool:
    """An exact catalogue identity need not have a unique name; name joins do."""
    return (exact or evidence._unique_canonical(db, name) == oracle_id) and db.execute(
        "SELECT 1 FROM card WHERE (oracle_id = ? AND oracle_name IS NOT NULL AND oracle_name != ?) "
        "OR (oracle_name = ? AND oracle_id IS NOT NULL AND oracle_id != ? "
        "AND NOT EXISTS (SELECT 1 FROM scryfall_card other "
        "WHERE other.oracle_id = card.oracle_id AND other.name = card.oracle_name)) LIMIT 1",
        (oracle_id, name, name, oracle_id),
    ).fetchone() is None


def _listing(
    db: sqlite3.Connection,
    group: Group,
    facet: Facet,
    query: str,
    owned: bool,
    offset: int,
    sort: Sort,
    guides: GuideIndex,
    tam_id: str,
    guide_priority_ids: tuple[str, ...],
) -> Listing:
    ids = tuple(dict.fromkeys(key[0] for key in guides))
    marks = ",".join("?" for _ in ids) or "NULL"
    where = [_LEGAL, "sc.oracle_id != ?", _GROUP_SQL[group].format(guides=marks)]
    params: list[object] = [MAX_TEXT, tam_id, *(ids if group == "support" else ())]
    catalog_group = group == "catalog"
    exact_order = ""
    exact_params: tuple[str, ...] = ()
    name_order = "sc.name COLLATE NOCASE"
    if catalog_group:
        db.create_function("tam_casefold", 1, str.casefold, deterministic=True)
        name_order = "tam_casefold(sc.name)"
    if catalog_group and query:
        query = query.casefold()
        where.append(f"instr({name_order}, ?) > 0")
        params.append(query)
        exact_order = (
            f"CASE WHEN {name_order} = ? THEN 0 "
            f"WHEN instr(' // ' || {name_order} || ' // ', ' // ' || ? || ' // ') > 0 "
            "THEN 1 ELSE 2 END, "
        )
        exact_params = (query, query)
    elif query:
        where.append(
            "(instr(lower(sc.name), lower(?)) > 0 OR instr(lower(sc.oracle_text), lower(?)) > 0)"
        )
        params.extend((query, query))
    if owned:
        where.append(
            "EXISTS (SELECT 1 FROM card c JOIN inventory i USING (card_id) "
            "WHERE c.oracle_id = sc.oracle_id AND typeof(i.owned_lower_bound) = 'integer' "
            "AND i.owned_lower_bound > 0)"
        )
    if facet in _RESTRICTED_ORACLE_FACETS and group == "lands":
        # Cheap candidate seed; it cannot grant a role without the exact proof.
        where.append(
            f"(sc.oracle_id IN ({marks}) OR lower(sc.oracle_text) LIKE '%spend this mana only%' "
            "OR lower(sc.oracle_text) LIKE '%spend that mana only%')"
        )
        params.extend(ids)
    elif facet == "guide" or facet in JOBS or (facet in _ROLES and facet != "fixing"):
        where.append(f"sc.oracle_id IN ({marks})")
        params.extend(ids)
    if facet == "studied":
        # Indexed cheap seed only; contradictory names/IDs, absent authorization,
        # and malformed or incomplete measurements still fail the exact reader.
        where.append(
            "EXISTS (SELECT 1 FROM observation o WHERE o.card_name = sc.name "
            "AND o.metric = 'inclusion_pct' AND o.data_class = ? "
            "AND o.cohort GLOB 'tam:edhrec_view:*' AND o.numerator > 0)"
        )
        params.append(OBSERVED_THEME_DATA_CLASS)
    rows: list[ListingRow] = []
    collected: list[tuple[CardSummary, evidence.Inclusion | None]] = []
    examined = 0
    accepted = 0
    limited = False
    priority_marks = ",".join("?" for _ in guide_priority_ids)
    priority_order = f"sc.oracle_id IN ({priority_marks}) DESC, " if priority_marks else ""
    direction = " DESC" if sort == "name_desc" else ""
    # Apply the opt-in binary preference before the scan cap and pagination.
    # Filtering still happens within the current card group and facet.
    sql = (
        _catalog_select(db)
        + " WHERE "
        + " AND ".join(where)
        + f" ORDER BY {exact_order}{priority_order}{name_order}{direction}, sc.oracle_id"
    )
    if not catalog_group:
        sql += " LIMIT ?"
    limit = () if catalog_group else (SCAN_LIMIT + 1,)
    for raw in db.execute(sql, (*params, *exact_params, *guide_priority_ids, *limit)):
        if not catalog_group and examined == SCAN_LIMIT:
            limited = True
            break
        examined += 1
        if catalog_group and accepted < offset:
            faces = _catalog_faces(raw)
            if faces is not None and (_catalog_identity_agrees(db, faces[0], faces[1], exact=True)):
                accepted += 1
            continue
        basis = _basis(raw, guides, include_catalog=group == "catalog")
        if basis is None:
            continue
        card, _ = basis
        if group != "catalog" and group not in card["groups"]:
            continue
        if not _catalog_identity_agrees(db, card["oracle_id"], card["name"], exact=catalog_group):
            continue
        if facet == "fixing":
            if card["guide_notes"]:
                # Curated spending limits override possible colours from the catalog.
                if "fixing" not in card["guide_roles"]:
                    continue
            elif "fixing" not in card["facts"] and "fixing" not in card["oracle_roles"]:
                continue
        elif (
            facet in _ROLES
            and facet not in card["guide_roles"]
            and facet not in card["oracle_roles"]
        ):
            continue
        if facet in JOBS and not any(facet in note["jobs"] for note in card["guide_notes"]):
            continue
        if facet == "multiplayer" and "opponents_text" not in card["facts"]:
            continue
        if facet == "guide" and not any(
            note["recommendation"] is not None for note in card["guide_notes"]
        ):
            continue
        sample = None
        if facet == "studied":
            observed, evidence_limited = evidence._observations(db, card["oracle_id"])
            if evidence_limited:
                limited = True
            sample = next(
                (
                    item
                    for item in observed
                    if item["status"] == "recorded" and (item["n"] or 0) > 0
                ),
                None,
            )
            if sample is None:
                continue
        if sort == "evidence_first":
            collected.append((card, sample))
        elif accepted >= offset:
            if len(rows) == PAGE_SIZE:
                return {"rows": rows, "next_offset": accepted, "limited": limited}
            rows.append(
                {
                    **card,
                    "ownership": evidence._ownership(db, card["oracle_id"]),
                    "sample": sample,
                    "evidence": None,
                }
            )
        accepted += 1
    if sort == "evidence_first":
        # Global ordering before pagination; the scan cap still bounds work
        # and is reported through limited instead of silently truncating.
        orderings, available = projection.ordering_for(
            db, {card["oracle_id"]: card["name"] for card, _ in collected}
        )
        if available:
            collected.sort(
                key=lambda item: (
                    -orderings[item[0]["oracle_id"]].key,
                    item[0]["name"].casefold(),
                    item[0]["oracle_id"],
                )
            )
        # Unavailable evidence keeps the exact default (scan) order.
        page = collected[offset : offset + PAGE_SIZE]
        rows = []
        for card, sample in page:
            row: ListingRow = {
                **card,
                "ownership": evidence._ownership(db, card["oracle_id"]),
                "sample": sample,
                "evidence": _evidence_view(orderings[card["oracle_id"]], available),
            }
            rows.append(row)
        next_offset = offset + PAGE_SIZE if offset + PAGE_SIZE < len(collected) else None
        return {
            "rows": rows,
            "next_offset": next_offset,
            "limited": limited,
            "evidence_order": "evidence_first" if available else "evidence_unavailable",
        }
    return {"rows": rows, "next_offset": None, "limited": limited}


def _card_basis(
    db: sqlite3.Connection,
    oracle_id: str,
    tam_id: str,
    guides: GuideIndex,
    *,
    include_catalog: bool = False,
) -> tuple[CardSummary, str] | None:
    if oracle_id == tam_id or not evidence._ORACLE_ID.fullmatch(oracle_id):
        return None
    raw = db.execute(
        _catalog_select(db) + " WHERE " + _LEGAL + " AND sc.oracle_id = ?", (MAX_TEXT, oracle_id)
    ).fetchone()
    basis = _basis(raw, guides, include_catalog=include_catalog) if raw is not None else None
    if basis is not None and not _catalog_identity_agrees(
        db, oracle_id, basis[0]["name"], exact=include_catalog
    ):
        return None
    return basis


def card_summary(
    db: sqlite3.Connection,
    oracle_id: str,
    tam_id: str,
    guide_notes: Sequence[GuideNote] = (),
    *,
    include_catalog: bool = False,
) -> CardSummary | None:
    """Exact classified parent, for an already authorized reader's own snapshot."""
    basis = _card_basis(
        db, oracle_id, tam_id, _public_guides(guide_notes), include_catalog=include_catalog
    )
    return basis[0] if basis else None


def _fit_shortlist(db: sqlite3.Connection, tam_id: str) -> list[walker_fit.FitLink]:
    links: list[walker_fit.FitLink] = []
    for oracle_id in walker_fit.priority_ids():
        basis = _card_basis(db, oracle_id, tam_id, {})
        if basis is None:
            continue
        card, printed = basis
        if "planeswalkers" in card["groups"] and walker_fit.for_card(
            oracle_id, card["name"], printed
        ):
            links.append({"oracle_id": oracle_id, "name": card["name"]})
    return links


def query_local(
    db: sqlite3.Connection,
    scope: Scope,
    *,
    authorize: Callable[[sqlite3.Connection, Scope], str],
    group: Group = "planeswalkers",
    facet: Facet = "all",
    query: str = "",
    owned: bool = False,
    offset: int = 0,
    sort: Sort = "name_asc",
    oracle_id: str | None = None,
    guide_notes: Sequence[GuideNote] = (),
    guide_loader: Callable[[sqlite3.Connection], Sequence[GuideNote]] | None = None,
    tip_loader: Callable[[], list[GuideTip]] | None = None,
) -> Listing | Detail:
    """Use the caller's one read transaction for authorization, catalog and evidence."""
    tam_id = authorize(db, scope)
    if (
        group not in _GROUP_SQL
        or facet not in ("all", "guide", "multiplayer", "studied", *_ROLES, *JOBS)
        or sort not in ("name_asc", "name_desc", "guide_first", "evidence_first")
        or type(offset) is not int
        or offset < 0
        or (group != "catalog" and offset > SCAN_LIMIT)
        or len(query) > MAX_QUERY
        or "\0" in query
    ):
        raise ValueError("invalid discovery query")
    if (
        oracle_id is None
        and group == "catalog"
        and (facet != "all" or sort not in ("name_asc", "name_desc"))
    ):
        raise ValueError("catalog requires name order without a role facet")
    if guide_loader is not None:
        guide_notes = (*guide_notes, *guide_loader(db))
    guides = _public_guides(guide_notes)
    if oracle_id is None:
        use_guide_order = sort == "guide_first"
        preferred = _guide_priority_ids(tam_id, guide_notes, guides) if use_guide_order else ()
        answer = _listing(
            db, group, facet, query.strip(), owned, offset, sort, guides, tam_id, preferred
        )
        if use_guide_order:
            answer["evidence_order"] = "attributed_guide_only"
        if tip_loader is not None and offset == 0 and group != "catalog":
            answer["tips"] = tip_loader()
        if (
            group == "planeswalkers"
            and facet == "all"
            and not query.strip()
            and not owned
            and offset == 0
        ):
            links = _fit_shortlist(db, tam_id)
            if links:
                answer["fit_shortlist"] = links
        return answer
    basis = _card_basis(db, oracle_id, tam_id, guides, include_catalog=True)
    if basis is None:
        raise evidence.ScopeError
    card, printed = basis
    lists, lists_limited = evidence._decklists(db, oracle_id, tam_id)
    views, views_limited = evidence._observations(db, oracle_id)
    ordering, available = projection.ordering_for(db, {oracle_id: card["name"]})
    detail: Detail = {
        **card,
        "walker_fit": None,
        "oracle_text": printed,
        "evidence": _evidence_view(ordering[oracle_id], available),
        "ownership": evidence._ownership(db, oracle_id),
        "inclusion": lists + views,
        "limited": lists_limited or views_limited,
    }
    if "planeswalkers" in card["groups"]:
        detail["walker_fit"] = walker_fit.for_card(oracle_id, card["name"], printed)
    if detail["walker_fit"] is None:
        del detail["walker_fit"]
    return detail


def read(
    directory: str | Path | None,
    scope: Scope,
    *,
    authorize: Callable[[sqlite3.Connection, Scope], str],
    group: Group = "planeswalkers",
    facet: Facet = "all",
    query: str = "",
    owned: bool = False,
    offset: int = 0,
    sort: Sort = "name_asc",
    oracle_id: str | None = None,
    guide_notes: Sequence[GuideNote] = (),
    guide_loader: Callable[[sqlite3.Connection], Sequence[GuideNote]] | None = None,
    tip_loader: Callable[[], list[GuideTip]] | None = None,
) -> Listing | Detail:
    """Production boundary: no store creation, migrations, writes, or outside requests."""
    try:
        with evidence.read_snapshot(directory) as db:
            return query_local(
                db,
                scope,
                authorize=authorize,
                group=group,
                facet=facet,
                query=query,
                owned=owned,
                offset=offset,
                sort=sort,
                oracle_id=oracle_id,
                guide_notes=guide_notes,
                guide_loader=guide_loader,
                tip_loader=tip_loader,
            )
    except (OSError, RuntimeError, sqlite3.Error) as error:
        raise ShortlistRefused("store_unavailable") from error
