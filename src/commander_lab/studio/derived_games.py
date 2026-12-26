"""Variant games taken from the base game instead of being played (#2523).

Two lists that differ in a few slots share every shuffle. When no replaced card ever comes up in
the base game, the variant game is the same game, so its result can be copied. The copy is a model
of a game, never a played one: it is marked ``source: "derived"``, the first and then every tenth
such game is played all the same and compared by its transcript hash, and one difference ends the
copying for the whole series (Owner decision of 2026-12-23).

This module decides no Magic rule. It reads the log the engine wrote and refuses whenever the log
leaves open whether a replaced card could have mattered: every library search other than for lands,
every choice among revealed cards and every card selection it does not know means "play the game".
Of an opponent's picks that holds for those from a hidden zone. A shuffle of the tested library that
no logged search for lands explains means the same. What a log cannot show (cards looked at and put back without a decision, including Scry/Surveil
cards kept on top) is what the repeated games are for.
"""

from __future__ import annotations

import copy
import gzip
import json
import os
import re
import unicodedata
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from commander_lab.agents import derive_deck_plan
from commander_lab.agents.card_knowledge import card_facts
from commander_lab.agents.pilots import _norm_plan_name

if TYPE_CHECKING:
    from commander_lab.models import RulesDeckInput

    from .card_outcomes import GameExposure

#: Environment switch: ``0`` plays every game of a series.
DERIVE_GAMES_ENV = "COMMANDER_LAB_STUDIO_DERIVE_GAMES"
#: With more replaced cards almost every game shows one of them; waiting for the base game
#: before the variant starts would then cost more than it saves.
MAX_SWAPS = 4
#: One in this many games that could be copied is played and compared, the first one included.
SPOT_CHECK_EVERY = 10

#: Plan fields the pilot does not read: the arm's own id and prose built from card counts.
_PLAN_TEXT = ("deck_id", "win_condition", "win_axes", "provenance")
#: Decisions that pick objects; only for these the log marks picks from a hidden zone.
_CARD_PICKS = frozenset({"choose_object", "target"})
#: Decisions whose prompt names a card in play or being paid for, never one from a library.
_NO_CARD_CHOICE = frozenset(
    {
        "priority",
        "mana_payment",
        "declare_attacker",
        "declare_blocker",
        "mulligan",
        "trigger_order",
    }
)
_CARD_WORD = re.compile(r"\bcards?\b|\blibrar", re.IGNORECASE)
_LAND_TYPES = r"(?:land|plains|island|swamp|mountain|forest)"
_LAND_CHOICE = re.compile(
    rf"\b(?:(?:basic|snow|nonbasic) )*{_LAND_TYPES}(?:(?:, or |, | or | and ){_LAND_TYPES})* cards?\b",
    re.IGNORECASE,
)
_NON_LAND_TYPES = re.compile(
    r"\b(?:creatures?|artifacts?|enchantments?|instants?|sorcer(?:y|ies)|planeswalkers?|"
    r"battles?|permanents?|nonland|spells?|legendary|tribal|kindred|tokens?)\b",
    re.IGNORECASE,
)
_BEFORE_MIXED_CHOICE = re.compile(
    r"(?:\bor|\band|,)\s*(?:(?:a|an|one|two|up to)\s+)?$", re.IGNORECASE
)
_AFTER_MIXED_CHOICE = re.compile(
    r"^\s*(?:,\s*)?(?:or\s+(?!it\b|them\b|onto\b|into\b)|and\s+(?:a|an|other|another)\b)",
    re.IGNORECASE,
)
#: Selections of cards that are in the log already (hand, graveyard, the commander) or are named
#: there once they matter (scry and surveil: put away by name, or left on top and caught by spot
#: checks). Any prompt mentioning search/look/reveal/top/face down/library is rejected unless it is
#: one of the exact Scry/Surveil or mulligan-bottom templates below.
_EXACT_MULLIGAN_BOTTOM = re.compile(
    r"^Select a card \(\d+ more\) to put on the bottom of your library$", re.IGNORECASE
)
_SCRY_SURVEIL_CHOICE = re.compile(r"\((?:Scry|Surveil)\)$", re.IGNORECASE)
_UNSAFE_CHOICE_WORD = re.compile(
    r"\b(?:search(?:es|ed|ing)?|looks?|reveals?|top|face[- ]down)\b", re.IGNORECASE
)
_KNOWN_CHOICE = re.compile(
    r"^(?:(?:Select|Choose)\b[^.]*\bto discard\b|Discard\b"
    r"|(?:Select|Choose|Put)\b[^.]*\bfrom your (?:hand|graveyard)\b"
    r"|Draw how many cards)"
    r"|\bto command zone instead\b",
    re.IGNORECASE,
)
_FOREIGN_LIBRARY_ACTION = re.compile(
    r"\b(?:looks? at|reveals?|search(?:es)?|exiles?|mills?)\b[^.]*?"
    r"\b(?:(?P<owner>\w+(?:'s)?)\s+librar|(?P<other>(?:each|target|another)\s+(?:opponent|player))\b(?=[^.]*\blibrar))"
    r"|\bputs?\b[^.]*?\b(?P<put_owner>\w+(?:'s)?)\s+librar",
    re.IGNORECASE,
)
_FOREIGN_PLAYER_LIBRARY_VERB = re.compile(
    r"\b(?:each|target|another)\s+(?:opponent|player)\b[^.]*"
    r"\b(?:mills?\b|(?:exiles?|search(?:es)?)\b[^.]*\blibrar)",
    re.IGNORECASE,
)
_THEIR_BASIC_LAND_SEARCH = re.compile(
    r"search(?:es)?\s+their\s+library\s+for\s+(?:a|up to (?:one|two))\s+basic\s+land\s+cards?"
    r"(?=\s*(?:\.|$)|,\s*(?:put|reveal|then)\b)",
    re.IGNORECASE,
)
_FACE_DOWN_EXILE = re.compile(r"\bexile\b[^.]*\bface[- ]down\b", re.IGNORECASE)
_OBJECT_TAG = re.compile(r"\[[0-9a-f]{3}\]")
#: A selection from these zones is no library search and explains no shuffle.
_OTHER_ZONE = re.compile(r"\b(?:hand|graveyard)\b", re.IGNORECASE)
_SEARCHES_A_LIBRARY = re.compile(r"\bsearch(?:es)?\s+(?:your|their)\s+library\b", re.IGNORECASE)


def derivation_enabled() -> bool:
    return os.environ.get(DERIVE_GAMES_ENV, "").strip().lower() not in {"0", "false", "off", "no"}


class DerivationRefuted(RuntimeError):
    """A repeated game differed after copied results had already been counted."""


def _fold_ascii(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text).replace("\ua789", "")
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


@dataclass(frozen=True)
class SwapRule:
    """The replaced cards of an aligned pair of decks."""

    removed: tuple[str, ...]
    added: tuple[str, ...]
    #: No replaced card is or may be a land, so a search for lands cannot tell the decks apart.
    lands_untouched: bool

    @property
    def markers(self) -> tuple[str, ...]:
        """How a removed card would appear in a log line: whole name, faces, escaped and ASCII."""
        names = {part for name in self.removed for part in (name, *name.split(" // "))}
        variants = {variant for name in names for variant in (name, _fold_ascii(name))}
        spellings = {
            json.dumps(variant, ensure_ascii=flag)[1:-1]
            for variant in variants
            for flag in (False, True)
        }
        return tuple(sorted(spelling.casefold() for spelling in spellings))


def _is_nonland(name: str) -> bool:
    facts = card_facts(name)
    return facts is not None and "land" not in facts.type_line.casefold()


def _plan_name_keys(name: str) -> frozenset[str]:
    stripped = _norm_plan_name(name)
    parts = {_norm_plan_name(part) for part in name.split(" // ") if part.strip()}
    return frozenset({stripped, *parts})


def _plan_without(deck: RulesDeckInput, swapped: frozenset[str]) -> dict[str, object]:
    """What the pilot reads of a deck's plan, without the entries that name a replaced card."""
    plan = {k: v for k, v in derive_deck_plan(deck).as_dict().items() if k not in _PLAN_TEXT}

    def _matches(name: str) -> bool:
        return bool(_plan_name_keys(name) & swapped)

    def _keep(value: object) -> object:
        if isinstance(value, dict):
            return {k: _keep(v) for k, v in value.items() if not _matches(str(k))}
        if isinstance(value, list):
            return [_keep(v) for v in value if not _names_swapped(v, swapped)]
        return value

    return {key: _keep(value) for key, value in plan.items()}


def _names_swapped(entry: object, swapped: frozenset[str]) -> bool:
    if isinstance(entry, str):
        return bool(_plan_name_keys(entry) & swapped)
    if isinstance(entry, dict):
        cards = entry.get("cards")
        return isinstance(cards, list) and any(_names_swapped(card, swapped) for card in cards)
    return False


def swap_rule(base: RulesDeckInput, variant: RulesDeckInput) -> SwapRule | str:
    """The rule for this pair of decks, or why no game of it may be copied (German, for users)."""
    if (
        base.commander_names != variant.commander_names
        or len(base.mainboard) != len(variant.mainboard)
        or base.sideboard != variant.sideboard
    ):
        return "Commander, Kartenzahl oder Sideboard verschieden"
    swaps = [(a, b) for a, b in zip(base.mainboard, variant.mainboard, strict=True) if a != b]
    if not swaps:
        return "gleiche Listen: ein Kontrolllauf wird ganz gespielt"
    if len(swaps) > MAX_SWAPS:
        return f"{len(swaps)} verschiedene Plätze, abgeleitet wird bis {MAX_SWAPS}"
    removed = tuple(sorted({a for a, _ in swaps}))
    added = tuple(sorted({b for _, b in swaps}))
    swapped = frozenset(key for name in removed + added for key in _plan_name_keys(name))
    if _plan_without(base, swapped) != _plan_without(variant, swapped):
        return "die Spielpläne der Decks unterscheiden sich über die getauschten Karten hinaus"
    return SwapRule(removed, added, all(_is_nonland(name) for name in removed + added))


def _asks_only_for_lands(prompt: str) -> bool:
    """``Select a basic land card``, never mixed prompts like ``a creature or a land card``."""
    match = _LAND_CHOICE.search(prompt)
    if match is None:
        return False
    if _NON_LAND_TYPES.search(prompt):
        return False
    if _BEFORE_MIXED_CHOICE.search(prompt[: match.start()]):
        return False
    if _AFTER_MIXED_CHOICE.search(prompt[match.end() :]):
        return False
    return not re.search(r"\bcards?\b", _LAND_CHOICE.sub("", prompt), re.IGNORECASE)


def _is_known_safe_choice(prompt: str) -> bool:
    if _EXACT_MULLIGAN_BOTTOM.match(prompt):
        return True
    if _SCRY_SURVEIL_CHOICE.search(prompt):
        return not re.search(
            r"\b(?:search(?:es|ed|ing)?|reveals?|face[- ]down)\b", prompt, re.IGNORECASE
        )
    if _UNSAFE_CHOICE_WORD.search(prompt) or re.search(r"\blibrar", prompt, re.IGNORECASE):
        return False
    return _KNOWN_CHOICE.search(prompt) is not None


def _rules_text(entry: object) -> str:
    """The log lists a spell on the stack by its name and an ability by its text. Only an instant
    or sorcery carries out its text there; an ability of a permanent comes as its own entry."""
    facts = card_facts(str(entry))
    if facts is None or not re.search(r"\b(?:instant|sorcery)\b", facts.type_line, re.IGNORECASE):
        return str(entry)
    return f"{entry} {facts.oracle_text}"


def _opponent_frame_may_touch_own_library(
    prompt: str, source: object, stack: object, rule: SwapRule
) -> bool:
    stack_text = " ".join(map(_rules_text, stack if isinstance(stack, list) else [stack or ""]))
    shown = f"{prompt} {source or ''} {stack_text}"
    if _FACE_DOWN_EXILE.search(shown) or _FOREIGN_PLAYER_LIBRARY_VERB.search(shown):
        return True
    for match in _FOREIGN_LIBRARY_ACTION.finditer(shown):
        if match.group("other") is not None:
            return True
        owner = (match.group("owner") or match.group("put_owner") or "").casefold()
        if owner == "your":
            continue
        if (
            owner == "their"
            and match.group(0).casefold().startswith("search")
            and rule.lands_untouched
            and (
                _asks_only_for_lands(prompt) or _THEIR_BASIC_LAND_SEARCH.match(shown, match.start())
            )
        ):
            continue
        return True
    return False


def _is_library_search(prompt: str, decision_class: object, stack: object) -> bool:
    """A selection of lands out of the own library, which ends in one shuffle of it.

    The yes/no question before a search is none, nor is a pick from hand or graveyard. The log
    names the stack in no order, so one object on it has to search a library. When unsure it is
    none, and the shuffle stays unexplained.
    """
    if decision_class != "target" or _OTHER_ZONE.search(prompt) or not isinstance(stack, list):
        return False
    return any(_SEARCHES_A_LIBRARY.search(_rules_text(entry)) for entry in stack)


def _opponent_card_choice_is_unknown(
    prompt: str, record: Mapping[str, object], rule: SwapRule
) -> bool:
    """A pick of an opponent may be from our library unless the log says otherwise.

    The engine names the zone of picked cards: without ``private_selection`` all of them lay in a
    public zone. An empty pick names no zone. A discard is paid from the payer's own hand. A yes or
    no about a revealed card counts as a pick.
    """
    if record["decision_class"] == "choose_use":
        return re.search(r"\brevealed\b", prompt, re.IGNORECASE) is not None
    if record["decision_class"] not in _CARD_PICKS or not _CARD_WORD.search(prompt):
        return False
    if record["chosen"] and not record.get("private_selection"):
        return False
    if prompt.endswith("(discard cost)"):
        return False
    if rule.lands_untouched and _asks_only_for_lands(prompt):
        return False
    return not _is_known_safe_choice(prompt)


def _has_face_down_exile(record: Mapping[str, object], seat: int) -> bool:
    """A card of the tested seat lies face down in exile: it may be a replaced one."""
    players = record.get("players")
    return isinstance(players, list) and any(
        "(verdeckt)" in str(player.get("exile", ""))
        for player in players
        if player.get("seat") == seat
    )


# Cascade, discover and "reveal/exile until" put unnamed, unshuffled cards on the bottom of a
# library: a replaced card among them changes the hit, and no frame shows it. Not seen: a
# replacement effect that never uses the stack (Abundance).
_DIGS_THE_LIBRARY = re.compile(
    r"cascade|\bdiscover\b|until (?:you|they) (?:reveal|exile)|until [^.]*\b(?:is|are) revealed"
)


def _open_log(path: Path) -> Iterator[str]:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        yield from handle


def transcript_if_untouched(log: Path, seat: int, rule: SwapRule) -> str | None:
    """The transcript hash of a finished base game no replaced card can have touched, else ``None``.

    ``seat`` is the tested seat, counted from 0 as in the frames of the log.
    """
    try:
        lines = _open_log(log)
        next(lines)  # the header names decks, not cards in play
        markers = rule.markers
        land_turns: Counter[int] = Counter()
        searched = False  # since priority last passed: one search of lands may ask several times
        own_shuffles_before_play = 1
        result: Mapping[str, object] | None = None
        for line in lines:
            folded = line.casefold()
            if any(marker in folded for marker in markers):
                return None
            record = json.loads(line)
            if record["kind"] != "frame":
                result = record
                continue
            if _has_face_down_exile(record, seat):
                return None
            # rules text only: a permanent's name ("Cascade Bluffs") digs nothing
            stack = record.get("stack")
            entries = map(_rules_text, stack) if isinstance(stack, list) else [stack]
            source = card_facts(str(record.get("source")))
            shown = (
                source.oracle_text if source else record.get("source"),
                record["prompt"],
                *entries,
            )
            if any(_DIGS_THE_LIBRARY.search(str(text).casefold()) for text in shown):
                return None
            prompt = _OBJECT_TAG.sub("", str(record["prompt"]))
            if record["decision_class"] == "priority":
                searched = False
            if record["seat"] != seat:
                if _opponent_card_choice_is_unknown(
                    prompt, record, rule
                ) or _opponent_frame_may_touch_own_library(
                    prompt, record.get("source"), record.get("stack"), rule
                ):
                    return None
                continue
            if record["decision_class"] == "mulligan":
                own_shuffles_before_play += "Take mulligan" in record["chosen"]
            if record["decision_class"] in _NO_CARD_CHOICE or not _CARD_WORD.search(prompt):
                continue
            if _asks_only_for_lands(prompt):
                if not rule.lands_untouched:
                    return None
                if not searched and _is_library_search(
                    prompt, record["decision_class"], record.get("stack")
                ):
                    land_turns[record["turn"]] += 1
                    searched = True
            elif not _is_known_safe_choice(prompt):
                return None
        if result is None or result.get("status") != "finished":
            return None
        events = result["event_log"]
        if not isinstance(events, list):
            return None
        shuffles = Counter(
            event["turn"]
            for event in events
            if event["type"] == "LIBRARY_SHUFFLED" and event.get("target_player") == f"P{seat + 1}"
        )
        shuffles[1] = max(0, shuffles[1] - own_shuffles_before_play)
        # Each unprompted shuffle beyond the logged land searches could have gone through the deck.
        if any(count > land_turns[turn] for turn, count in shuffles.items()):
            return None
        return _transcript(result)
    except (OSError, EOFError, ValueError, KeyError, TypeError, StopIteration):
        return None  # an unreadable log proves nothing: the variant is played


def _transcript(result: Mapping[str, object]) -> str | None:
    sha = result.get("semantic_transcript_sha256")
    return sha if isinstance(sha, str) and sha else None


def played_transcript(log: Path) -> str | None:
    """The transcript hash of a finished game, or ``None`` when its log does not show one."""
    try:
        *_, last = _open_log(log)
        result = json.loads(last)
        return _transcript(result) if result.get("status") == "finished" else None
    except (OSError, EOFError, ValueError, AttributeError):
        return None


def derived_exposure(
    base: GameExposure,
    *,
    seat: int,
    game_id: str,
    deck_id: str,
    deck_hash: str | None,
    revision_id: str | None,
) -> GameExposure:
    """The base game's exposure under the variant's identity at the tested seat."""
    exposure = copy.deepcopy(base)
    exposure["game_id"] = game_id
    for row in exposure["seats"]:
        if row["seat"] == seat:
            row["deck_id"] = deck_id
            row["deck_hash"] = deck_hash
            row["revision_id"] = revision_id
    return exposure
