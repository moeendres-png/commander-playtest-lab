"""Decks for playing with friends: card pool, decklist reading, construction check, storage.

Anyone at the table may build a deck out of every card the pinned XMage can load (not only the
collection) or bring an own decklist. This module answers three questions about such a deck:
which cards are there (:func:`search_cards`), what does a pasted list say (:func:`read_list`) and
can the deck take a seat (:func:`check_text`).

The check covers deck construction on data (count, commander, singleton, colour identity,
Commander legality, engine support). It adjudicates no rule of play; it ends with the runner's
own construction gate (``engine_check.construction_check``), so a deck that passes here is not
refused there, and XMage's deck import still runs when the game starts. Legality comes from the
stored Scryfall facts, engine support from ``data/cards/xmage_card_facts.json``.

Nothing is dropped silently: every line that was not read, every unknown and every unsupported
card is a problem of the check. Only sideboard, maybeboard and companion lines are left out, and
their number is reported (``ignored``).
"""

from __future__ import annotations

import contextlib
import csv
import difflib
import io
import json
import re
import secrets
import threading
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from commander_lab.storage.atomic import atomic_write_json

from . import cache
from .deck_book import sim_readiness_status
from .decks import (
    _ACTIVE_SECTIONS,
    _CATEGORY_RE,
    _CSV_NAME_COLS,
    _CSV_QTY_COLS,
    _CSV_SECTION_COLS,
    _DASH_TRANSLATION,
    _HEADER_COUNT_RE,
    _MAX_LINE_CHARS,
    _SKIPPED_SECTIONS,
    _TYPE_HEADERS,
    _TYPO_TRANSLATION,
    DECK_SIZE,
    _clean_raw,
    _names_side_section,
    _scrub_amounts,
    _section_name,
    _strip_decklist_decorators,
    _tidy,
    color_set,
    copy_limit,
)
from .engine_check import construction_check
from .german_names import load_german_names
from .images import valid_image_url
from .store import StudioStore

SCHEMA = "studio-play-deck-1"
FOLDER = "play_decks"
DECK_ID = re.compile(r"\Apd-[0-9a-f]{12}\Z")
COLORS = "WUBRG"

# Guests on the home network reach this code: everything they send is bounded.
MAX_TEXT_CHARS = 60_000
MAX_LINES = 1_000
MAX_NAME_CHARS = 80
MAX_QUANTITY = 100
MAX_DECKS = 500
MAX_DECKS_PER_GUEST = 40
MAX_LINE_PROBLEMS = 60
MAX_SUGGESTIONS = 8
MAX_PAGE = 120

_SORTS = ("name", "mv", "rank")
_write_lock = threading.Lock()


class PlayDeckError(ValueError):
    """A request that cannot be carried out; ``message`` is German, ``message_en`` English."""

    def __init__(self, message: str, message_en: str) -> None:
        super().__init__(message)
        self.message = message
        self.message_en = message_en


class StaleDeckError(PlayDeckError):
    """Someone else saved the deck since it was opened."""


# ---------------------------------------------------------------------------------------------
# cards
# ---------------------------------------------------------------------------------------------


_PAIRS = re.compile(
    r"^(?:Partner\b|Friends forever|Choose a Background|Doctor's companion)", re.MULTILINE
)
_CREATURE_ELSEWHERE = re.compile(r"isn't on the battlefield, it's an? [^.]*\bcreature\b")


def _can_lead(type_line: str, oracle_text: str, power: object) -> bool:
    """Whether a card may be the only commander of a deck (CR 903.3 and its card texts)."""
    line, text = type_line.split(" // ")[0], oracle_text.split("\n//\n")[0]
    if "can be your commander" in text:
        return True
    if "Legendary" not in line:
        return False
    if "Creature" in line or _CREATURE_ELSEWHERE.search(text):
        return True
    return ("Vehicle" in line or "Spacecraft" in line) and power is not None


@dataclass(frozen=True, slots=True)
class PoolCard:
    """One card of the public card data with what deck construction asks about it."""

    oracle_id: str
    name: str
    engine_name: str
    front_name: str
    type_line: str
    mana_cost: str
    mana_value: float
    oracle_text: str
    identity: str
    legality: str
    supported: bool
    rank: int
    power: str | None
    toughness: str | None
    image: str | None
    image_back: str | None
    key: str
    front_key: str
    haystack: str
    types: frozenset[str]
    leads: bool
    pairs: bool

    @property
    def playable(self) -> bool:
        return self.legality == "legal" and self.supported

    @property
    def front_type(self) -> str:
        return self.type_line.split(" // ")[0]

    @property
    def front_text(self) -> str:
        return self.oracle_text.split("\n//\n")[0]

    @property
    def is_basic(self) -> bool:
        return self.type_line.startswith("Basic ")

    def row(self) -> dict[str, object]:
        """The card as the search answers it."""
        return {
            "name": self.name,
            "mana_cost": self.mana_cost,
            "mana_value": self.mana_value,
            "type_line": self.type_line,
            "oracle_text": self.oracle_text,
            "color_identity": self.identity,
            "power": self.power,
            "toughness": self.toughness,
            "image": self.image,
            "image_back": self.image_back,
        }


def name_key(name: str) -> str:
    """Lookup key of a card name: no case, accents, typographic quotes or double spaces."""
    if name.isascii():
        return " ".join(name.lower().split())
    text = name.translate(_TYPO_TRANSLATION).translate(_DASH_TRANSLATION)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    return " ".join(text.replace("æ", "ae").replace("œ", "oe").split())


def _loose(key: str) -> str:
    """The letters and digits of a key only: ``Fire/Ice`` and ``Fire // Ice`` are one card."""
    return "".join(ch for ch in key if ch.isalnum())


def _identity(text: object) -> str:
    colors = color_set(str(text or ""))
    return "".join(color for color in COLORS if color in colors)


@dataclass(frozen=True)
class CardIndex:
    """Every card of the public card data, and the names that find it."""

    pool: tuple[PoolCard, ...] = ()
    by_key: Mapping[str, PoolCard] = field(default_factory=dict)
    by_loose: Mapping[str, PoolCard | None] = field(default_factory=dict)
    by_oracle: Mapping[str, PoolCard] = field(default_factory=dict)
    by_initial: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    @property
    def available(self) -> bool:
        return bool(self.by_oracle)

    def find(self, name: str) -> PoolCard | None:
        """The card of an English name (full, front or back face), or ``None``."""
        key = name_key(name)
        if not key:
            return None
        return self.by_key.get(key) or self.by_loose.get(_loose(key) or "-")

    def similar(self, name: str) -> list[str]:
        """Up to three card names close to a misspelt one."""
        key = name_key(name)
        names = self.by_initial.get(key[:1], ())
        near = difflib.get_close_matches(key, names, n=3, cutoff=0.82)
        return list(dict.fromkeys(self.by_key[hit].name for hit in near))


# The engine has these cards only in a digital set and its Commander validator refuses that set, so
# the import of a deck with one of them fails. Found by importing every card of the pool through the
# real bridge at the engine commit that starts with this; to be repeated when the pin changes
# (a test compares it with the live pin of config/rules_engines.json).
IMPORT_CHECKED_AT = "eefba8b06138"
_IMPORT_REFUSES = frozenset({"Goblin Gang Leader", "Mardu Outrider"})


def _is_meld_result(layout: str, mana_cost: object, type_line: str) -> bool:
    """The large back of two melded cards. The card data calls it legal, but no such card can be
    put into a deck and the engine's import refuses it. The front cards have a cost or are lands."""
    return layout == "meld" and not mana_cost and "Land" not in type_line


def _build_index(store: StudioStore) -> CardIndex:
    german = load_german_names()
    cards: list[PoolCard] = []
    for row in store.connection.execute(
        "SELECT oracle_id, name, front_name, layout, mana_cost, mana_value, type_line, "
        "oracle_text, color_identity, commander_legality, edhrec_rank, power, toughness, "
        "image_front, image_back FROM scryfall_card"
    ):
        name = str(row["name"])
        front = str(row["front_name"] or name)
        # The same spelling the game snapshots use (``card_fact.engine_name``).
        engine = name if row["layout"] == "split" else front
        german_names = german.names_for(row["oracle_id"]) or ()
        key, front_key = name_key(name), name_key(front)
        type_line, text = str(row["type_line"] or ""), str(row["oracle_text"] or "")
        cards.append(
            PoolCard(
                oracle_id=str(row["oracle_id"]),
                name=name,
                engine_name=engine,
                front_name=front,
                type_line=type_line,
                mana_cost=str(row["mana_cost"] or ""),
                mana_value=float(row["mana_value"] or 0),
                oracle_text=text,
                identity=_identity(row["color_identity"]),
                legality="not_legal"
                if _is_meld_result(str(row["layout"]), row["mana_cost"], type_line)
                else str(row["commander_legality"]),
                # "OK" means the pinned engine has the card and the runner's catalogue knows its
                # colour identity; the runner refuses every other card before the game.
                supported=sim_readiness_status(engine) == "OK" and engine not in _IMPORT_REFUSES,
                rank=int(row["edhrec_rank"] or 10**9),
                power=row["power"],
                toughness=row["toughness"],
                image=valid_image_url(row["image_front"]),
                image_back=valid_image_url(row["image_back"]),
                key=key,
                front_key=front_key,
                haystack=" ".join([key, *map(name_key, german_names)])
                + "\n"
                + " ".join(f"{type_line} {text}".casefold().split()),
                types=frozenset(name_key(type_line).replace("//", " ").split()),
                leads=_can_lead(type_line, text, row["power"]),
                pairs=_PAIRS.search(text) is not None
                or (
                    type_line.startswith("Legendary")
                    and ("Background" in type_line or "Time Lord Doctor" in type_line)
                ),
            )
        )
    # Several cards may share a name (a token sheet, an art card): the playable one owns it.
    order = {"legal": 0, "banned": 1}
    cards.sort(key=lambda card: (order.get(card.legality, 2), not card.supported, card.key))
    by_key: dict[str, PoolCard] = {}
    for rank in range(3):
        group = [card for card in cards if order.get(card.legality, 2) == rank]
        for card in group:
            by_key.setdefault(card.key, card)
        for card in group:
            by_key.setdefault(card.front_key, card)
        for card in group:
            for face in card.name.split(" // ")[1:]:
                by_key.setdefault(name_key(face), card)
    by_loose: dict[str, PoolCard | None] = {}
    initials: dict[str, list[str]] = defaultdict(list)
    for key, card in by_key.items():
        if card.legality in order:
            loose = _loose(key)
            known = by_loose.get(loose, card)
            by_loose[loose] = card if known is card else None  # two cards: never guess
            initials[key[:1]].append(key)
    return CardIndex(
        pool=tuple(sorted((c for c in cards if c.playable), key=lambda card: card.key)),
        by_key=by_key,
        by_loose=by_loose,
        by_oracle={card.oracle_id: card for card in cards},
        by_initial={initial: tuple(keys) for initial, keys in initials.items()},
    )


def card_index(store: StudioStore) -> CardIndex:
    """The card index of the store, built once per state of the imported card data."""
    return cache.cached(store, ("play_card_index",), lambda: _build_index(store))


def warm_up(open_store: Callable[[], StudioStore]) -> None:
    """Build the index ahead of the first search (about a second)."""
    store = open_store()
    try:
        card_index(store)
    finally:
        store.close()


# ---------------------------------------------------------------------------------------------
# commanders
# ---------------------------------------------------------------------------------------------

_PARTNER = re.compile(r"^Partner(?: \(|$)", re.MULTILINE)
_PARTNER_WITH = re.compile(r"^Partner with ([^(\n]+?)(?: \(|$)", re.MULTILINE)
_PARTNER_GROUP = re.compile(r"^(?:Partner—([^(\n]+?)|(Friends forever))(?: \(|$)", re.MULTILINE)
_BACKGROUND = re.compile(r"^Choose a Background\b", re.MULTILINE)
_COMPANION = re.compile(r"^Doctor's companion\b", re.MULTILINE)
_CHOOSES_COLOR = re.compile(r"is your commander, choose a color before the game begins")


def _is_background(card: PoolCard) -> bool:
    return "Legendary" in card.front_type and "Background" in card.front_type.split()


def _is_doctor(card: PoolCard) -> bool:
    return card.front_type.partition(" — ")[2].strip() == "Time Lord Doctor"


def can_pair(one: PoolCard, two: PoolCard) -> bool:
    """Whether two cards may command a deck together (CR 702.124)."""
    first, second = one.front_text, two.front_text
    # "Partner with" is also printed on creatures that are not legendary; they lead no deck.
    if one is two or not all(card.leads or _is_background(card) for card in (one, two)):
        return False
    if _PARTNER.search(first) and _PARTNER.search(second):
        return True

    def names(card: PoolCard, other: PoolCard) -> bool:
        hit = _PARTNER_WITH.search(card.front_text)
        return hit is not None and name_key(hit.group(1)) == other.front_key

    if names(one, two) and names(two, one):
        return True
    groups = [
        {(a or b).casefold() for a, b in _PARTNER_GROUP.findall(text)} for text in (first, second)
    ]
    if groups[0] & groups[1]:
        return True
    return any(
        (_BACKGROUND.search(a.front_text) and _is_background(b))
        or (_COMPANION.search(a.front_text) and _is_doctor(b))
        for a, b in ((one, two), (two, one))
    )


# ---------------------------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------------------------


def search_cards(
    index: CardIndex,
    *,
    q: str = "",
    identity: str | None = None,
    type_words: str = "",
    mv_min: float | None = None,
    mv_max: float | None = None,
    commanders: bool = False,
    partner_of: str = "",
    sort: str = "name",
    offset: int = 0,
    limit: int = 60,
) -> dict[str, object]:
    """One page of the pool. ``identity`` is a colour set such as ``WUG``: only cards within it;
    ``C`` means colourless only, ``None`` or empty no limit. ``partner_of`` names a commander
    and leaves the cards that may stand beside it. A hit in the name comes before one in the
    rules text, whatever the sorting."""
    if sort not in _SORTS:
        raise PlayDeckError("Unbekannte Sortierung.", "Unknown sorting.")
    wanted = {word for word in name_key(type_words).split() if word}
    outside = set(COLORS) - set(identity.upper()) if identity else set()
    phrase = name_key(q)
    words = phrase.split()
    lead = index.find(partner_of) if partner_of else None
    if partner_of and lead is None:
        return {"total": 0, "cards": []}

    found: list[tuple[int, PoolCard]] = []
    for card in index.pool:
        if outside and not outside.isdisjoint(card.identity):
            continue
        if mv_min is not None and card.mana_value < mv_min:
            continue
        if mv_max is not None and card.mana_value > mv_max:
            continue
        place = 0
        if words:
            if not all(word in card.haystack for word in words):
                continue
            place = _place(card, phrase, words)
        if wanted and not wanted <= card.types:
            continue
        if commanders and not card.leads:
            continue
        if lead is not None and not (card.pairs and can_pair(lead, card)):
            continue
        found.append((place, card))
    if sort == "mv":
        found.sort(key=lambda hit: (hit[0], hit[1].mana_value, hit[1].key))
    elif sort == "rank":
        found.sort(key=lambda hit: (hit[0], hit[1].rank, hit[1].key))
    else:
        found.sort(key=lambda hit: (hit[0], hit[1].key))
    page = found[offset : offset + limit]
    rows = [card.row() for _, card in page]
    if commanders or lead is not None:
        for row, (_, card) in zip(rows, page, strict=True):
            row["partner"] = card.pairs
    return {"total": len(found), "cards": rows}


def _place(card: PoolCard, phrase: str, words: Sequence[str]) -> int:
    """0 the name itself, 1 its start, 2 a word of it, 3 anywhere in a name, 4 the text."""
    if phrase in (card.key, card.front_key):
        return 0
    if card.key.startswith(phrase):
        return 1
    if f" {phrase}" in card.key:
        return 2
    names = card.haystack.split("\n", 1)[0]
    return 3 if all(word in names for word in words) else 4


# ---------------------------------------------------------------------------------------------
# reading a decklist
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    """One card line that was read. ``block`` counts the parts set apart by blank lines."""

    quantity: int
    card: PoolCard
    commander: bool
    block: int


@dataclass(frozen=True)
class Unread:
    """One line that names no known card. ``kept`` is the line as it stays in the deck text."""

    line: int
    kept: str
    commander: bool
    message: str
    message_en: str
    similar: tuple[str, ...] = ()


@dataclass
class ReadList:
    entries: list[Entry] = field(default_factory=list)
    side: list[Entry] = field(default_factory=list)
    unread: list[Unread] = field(default_factory=list)
    ignored: int = 0
    title: str = ""


_COMMANDER_HEADERS = frozenset({"commander", "commanders", "kommandeur", "kommandeure", "cmdr"})
_MAIN_HEADERS = (
    _ACTIVE_SECTIONS
    | _TYPE_HEADERS
    | {"hauptdeck", "kreaturen", "spontanzauber", "hexereien", "artefakte", "verzauberungen"}
    | {"länder", "planeswalker", "main deck", "decklist", "deckliste"}
)
_SIDE_HEADERS = _SKIPPED_SECTIONS | {"side", "maybe board", "side board", "tokens & extras"}
_COMMANDER_MARK = re.compile(
    r"\*\s*(?:cmdr|commander)\s*\*|#\s*!\s*commander\b|\(\s*(?:commander|cmdr|kommandeur)\s*\)",
    re.IGNORECASE,
)
_COMMANDER_LINE = re.compile(r"^(?:commanders?|cmdr|kommandeur)\s*:\s*(\S.*)$", re.IGNORECASE)
_QUANTITY = re.compile(r"^(?:[-*•]\s+)?(\d{1,9})(?:\s*[xX\u00d7]\s+|[xX\u00d7](?=\S)|\s+)(\S.*)$")
_QUANTITY_BEHIND = re.compile(r"^(\S.*?)\s+(?:[xX\u00d7]\s*(\d{1,3})|(\d{1,3})\s*[xX\u00d7])$")
_NAME_COLUMNS = (*_CSV_NAME_COLS, "kartenname", "karte", "cardname", "card_name")
_QUANTITY_COLUMNS = (*_CSV_QTY_COLS, "anzahl", "menge", "amount")
_SECTION_COLUMNS = (*_CSV_SECTION_COLS, "bereich", "kategorie", "board type")
_COMMANDER_COLUMNS = ("is_commander", "commander", "kommandeur", "cmdr")
_TRUTHY_COMMANDER = frozenset(
    {"true", "1", "yes", "ja", "y", "x", "commander", "cmdr", "kommandeur"}
)


class _Reader:
    def __init__(self, index: CardIndex) -> None:
        self.index = index
        self.found = ReadList()
        self.suggested = 0

    # ----- names -----

    def _card(self, name: str) -> PoolCard | list[str] | None:
        """The card of a name; a list when a German name means several cards; else ``None``."""
        plain = name.strip().strip('"').strip()
        card = self.index.find(name) or self.index.find(plain)
        if card is not None:
            return card
        ids = sorted(load_german_names().oracle_ids(plain))
        cards = [self.index.by_oracle[item] for item in ids if item in self.index.by_oracle]
        if len(cards) == 1:
            return cards[0]
        return [item.name for item in cards] or None

    def _note(
        self,
        line: int,
        raw: str,
        message: str,
        english: str,
        commander: bool = False,
        similar: Sequence[str] = (),
    ) -> None:
        kept = _clean_raw(raw)
        self.found.unread.append(
            Unread(
                line,
                kept,
                commander,
                f"Zeile {line}: {message}",
                f"Line {line}: {english}",
                tuple(similar),
            )
        )

    def add(
        self, line: int, raw: str, quantity: int | None, name: str, commander: bool, block: int
    ) -> None:
        cleaned = _strip_decklist_decorators(_tidy(_scrub_amounts(name)) if name else "")
        hit = self._card(cleaned) if cleaned else None
        if hit is None and quantity is None and (behind := _QUANTITY_BEHIND.match(cleaned)):
            other = self._card(behind.group(1))
            if isinstance(other, PoolCard):
                hit, quantity = other, int(behind.group(2) or behind.group(3))
        amount = 1 if quantity is None else quantity
        if not cleaned:
            self._note(line, raw, "Kartenname fehlt.", "card name is missing.", commander)
        elif isinstance(hit, list):
            names = ", ".join(hit[:4])
            self._note(
                line,
                raw,
                f"„{cleaned}“ ist mehrdeutig ({names}). Bitte den englischen Namen schreiben.",
                f"“{cleaned}” is ambiguous ({names}). Please use the English name.",
                commander,
            )
        elif hit is None:
            near: list[str] = []
            if self.suggested < MAX_SUGGESTIONS:
                self.suggested += 1
                near = self.index.similar(cleaned)
            hint = f" Meintest du {' oder '.join(near)}?" if near else ""
            hint_en = f" Did you mean {' or '.join(near)}?" if near else ""
            self._note(
                line,
                raw,
                f"„{_clean_raw(cleaned)}“ ist keine bekannte Karte.{hint}",
                f"“{_clean_raw(cleaned)}” is not a known card.{hint_en}",
                commander,
                near,
            )
        elif not 1 <= amount <= MAX_QUANTITY:
            self._note(
                line,
                raw,
                f"Anzahl {amount} geht nicht (1 bis {MAX_QUANTITY}).",
                f"quantity {amount} is not possible (1 to {MAX_QUANTITY}).",
                commander,
            )
        else:
            self.found.entries.append(Entry(amount, hit, commander, block))

    def leave_out(self, quantity: int | None, name: str, block: int) -> None:
        """A sideboard line: counted as left out; kept aside in case the commander is there."""
        self.found.ignored += 1
        card = self._card(_strip_decklist_decorators(name))
        if isinstance(card, PoolCard):
            self.found.side.append(Entry(quantity or 1, card, False, block))

    # ----- plain lists -----

    def read_lines(self, lines: Sequence[str]) -> None:
        section, block, gap = "main", 0, False
        # Every heading read as "Ramp (9)": its line, its text, the quantities below it.
        groups: list[tuple[int, str, list[int]]] = []
        below: list[int] = []
        about = primer = companion_read = False
        for number, raw in enumerate(lines, 1):
            line = raw.strip()
            comment = line.startswith("//")
            primer = comment and (primer or line == "// Primer:")
            if primer:
                continue
            if not line:
                gap = True
                # Arena sets the companion apart by a blank line, others the commander.
                led = any(entry.commander for entry in self.found.entries)
                if (section == "companion" and companion_read) or (section == "commander" and led):
                    section = "main"
                continue
            if gap:
                block, gap = block + 1, False
            if len(line) > _MAX_LINE_CHARS:
                self._note(
                    number,
                    line[:60],
                    f"zu lang (über {_MAX_LINE_CHARS} Zeichen).",
                    f"too long (over {_MAX_LINE_CHARS} characters).",
                )
                continue
            header = _section_name(line)
            if header == "about":
                about = True
                continue
            if about and line.casefold().startswith("name "):
                self.found.title = line[5:].strip()[:MAX_NAME_CHARS]
                about = False
                continue
            about = False
            if header in _COMMANDER_HEADERS:
                section, below = "commander", []
                continue
            if header in _SIDE_HEADERS:
                section, companion_read = "companion" if header == "companion" else "side", False
                below = []
                continue
            if header in _MAIN_HEADERS or self._is_group(line):
                section, below = "main", []
                if header not in _MAIN_HEADERS and _HEADER_COUNT_RE.search(line):
                    groups.append((number, line, below))
                continue
            if comment or line.startswith("#"):
                continue
            commander = section == "commander"
            if (named := _COMMANDER_LINE.match(line)) is not None:
                line, commander = named.group(1), True
            if _COMMANDER_MARK.search(line):
                line, commander = _COMMANDER_MARK.sub(" ", line).strip(), True
            aside = section in {"side", "companion"} and not commander
            if line.lower().startswith("sb:"):
                line, aside = line[3:].strip(), True
            tags = _CATEGORY_RE.findall(line)
            if any(_names_side_section(tag) for tag in tags):
                aside = True
            elif any(_leads(tag) for tag in tags):
                commander = True
            quantity, name = self._split(line)
            below.append(1 if quantity is None else quantity)
            if aside:
                companion_read = section == "companion"
                self.leave_out(quantity, name, block)
                continue
            self.add(number, raw, quantity, name, commander, block)
        # A count that fits neither the lines nor the cards below it may be a misspelt card.
        for number, line, quantities in groups:
            if int(re.findall(r"\d+", line)[-1]) not in (len(quantities), sum(quantities)):
                self._note(
                    number,
                    line,
                    f"„{line}“ ist weder eine Karte noch eine Überschrift mit passender Anzahl.",
                    f"“{line}” is neither a card nor a heading with a matching count.",
                )
        self.found.unread.sort(key=lambda item: item.line)

    def _split(self, line: str) -> tuple[int | None, str]:
        """Quantity and name of a line. A card whose own name starts with a number stays whole."""
        match = _QUANTITY.match(line)
        if match is None:
            return None, line
        if isinstance(self._card(_strip_decklist_decorators(line)), PoolCard):
            return None, line
        return int(match.group(1)), match.group(2)

    def _is_group(self, line: str) -> bool:
        """Whether a line is a heading such as ``Ramp (9)`` or ``Ramp:`` and no card."""
        name = _HEADER_COUNT_RE.sub("", line).strip()
        if name == line:
            name = line.removesuffix(":").strip()
        if name == line or not name[:1].isalpha() or name.casefold().startswith("sb"):
            return False
        return self._card(name) is None

    # ----- CSV -----

    def read_csv(self, text: str, delimiter: str) -> None:
        rows = csv.reader(io.StringIO(text), delimiter=delimiter)
        head: list[str] | None = None
        name_at = quantity_at = commander_at = -1
        section_at: list[int] = []
        try:
            for cells in rows:
                number = rows.line_num
                if not any(cell.strip() for cell in cells):
                    continue
                if head is None:
                    first_cell = cells[0].strip()
                    if first_cell.startswith(("#", "//")):
                        continue
                    head = [cell.strip().casefold() for cell in cells]
                    name_at = next(i for i, col in enumerate(head) if col in _NAME_COLUMNS)
                    quantity_at = next(
                        (i for i, col in enumerate(head) if col in _QUANTITY_COLUMNS), -1
                    )
                    commander_at = next(
                        (i for i, col in enumerate(head) if col in _COMMANDER_COLUMNS), -1
                    )
                    section_at = [i for i, col in enumerate(head) if col in _SECTION_COLUMNS]
                    continue
                name = cells[name_at].strip() if name_at < len(cells) else ""
                amount = cells[quantity_at].strip() if 0 <= quantity_at < len(cells) else "1"
                shown = f"{amount} {name}"[:_MAX_LINE_CHARS]
                tags = [cells[i] for i in section_at if i < len(cells)]
                is_cmd_col = (
                    0 <= commander_at < len(cells)
                    and cells[commander_at].strip().casefold() in _TRUTHY_COMMANDER
                )
                quantity = _csv_quantity(amount)
                if quantity is None or len(name) > _MAX_LINE_CHARS:
                    self._note(
                        number,
                        shown,
                        "Anzahl oder Name nicht lesbar.",
                        "quantity or name not readable.",
                    )
                elif any(_names_side_section(tag) or _is_side(tag) for tag in tags):
                    self.leave_out(quantity, name, 0)
                else:
                    marked = _COMMANDER_MARK.search(name) is not None
                    name = _COMMANDER_MARK.sub(" ", name).strip()
                    self.add(
                        number,
                        shown,
                        quantity,
                        name,
                        marked or is_cmd_col or any(map(_leads, tags)),
                        0,
                    )
        except csv.Error:
            self._note(rows.line_num, "", "CSV-Zeile nicht lesbar.", "CSV line not readable.")


def _csv_quantity(text: str) -> int | None:
    digits = text.strip().rstrip("xX").strip() or "1"
    return int(digits) if re.fullmatch(r"\d{1,4}", digits) else None


def _is_side(tag: str) -> bool:
    return _section_name(tag) in _SIDE_HEADERS


def _leads(tags: str) -> bool:
    """Whether a category list (``Commander{top},Ramp``) names the commander zone."""
    return any(
        part.split("{")[0].strip(" \t[]").casefold() in _COMMANDER_HEADERS
        for part in tags.split(",")
    )


def _csv_delimiter(line: str) -> str | None:
    """The delimiter when a line is the head of a table with a card name column."""
    for delimiter in (",", ";", "\t"):
        columns = [cell.strip().strip('"').casefold() for cell in line.split(delimiter)]
        if len(columns) > 1 and any(column in _NAME_COLUMNS for column in columns):
            return delimiter
    return None


def read_list(index: CardIndex, text: str) -> ReadList:
    """Read a decklist (plain, Arena, MTGO, Moxfield, Archidekt, Deckstats or CSV text)."""
    if len(text) > MAX_TEXT_CHARS:
        raise PlayDeckError(
            f"Die Liste ist zu lang ({len(text)} Zeichen, höchstens {MAX_TEXT_CHARS}).",
            f"The list is too long ({len(text)} characters, at most {MAX_TEXT_CHARS}).",
        )
    text = text.translate(_TYPO_TRANSLATION)
    lines = text.splitlines()
    if len(lines) > MAX_LINES:
        raise PlayDeckError(
            f"Die Liste hat zu viele Zeilen ({len(lines)}, höchstens {MAX_LINES}).",
            f"The list has too many lines ({len(lines)}, at most {MAX_LINES}).",
        )
    reader = _Reader(index)
    first = next(
        (
            stripped
            for line in lines
            if (stripped := line.strip()) and not stripped.startswith(("#", "//"))
        ),
        "",
    )
    delimiter = _csv_delimiter(first)
    if delimiter is not None:
        reader.read_csv(text, delimiter)
    else:
        reader.read_lines(lines)
    return reader.found


# ---------------------------------------------------------------------------------------------
# the check
# ---------------------------------------------------------------------------------------------


def _problem(
    kind: str, card: str | None, message: str, message_en: str, **more: object
) -> dict[str, object]:
    return {"kind": kind, "card": card, "message": message, "message_en": message_en, **more}


def _colors(identity: Iterable[str]) -> str:
    return "".join(color for color in COLORS if color in set(identity)) or "C"


@dataclass
class _Deck:
    commanders: list[PoolCard]
    main: dict[str, int]
    notes: list[dict[str, str]] = field(default_factory=list)

    @property
    def identity(self) -> frozenset[str]:
        return frozenset[str]().union(*(card.identity for card in self.commanders))


def _fits(commanders: Sequence[PoolCard], others: Iterable[PoolCard]) -> bool:
    """Whether these cards may command a deck of the others."""
    if len(commanders) == 1:
        if not commanders[0].leads:
            return False
    elif len(commanders) != 2 or not can_pair(*commanders):
        return False
    identity = set[str]().union(*(card.identity for card in commanders))
    return all(identity.issuperset(card.identity) for card in others)


def _read_commanders(found: ReadList) -> _Deck:
    """Commanders and main deck of a list. Where the list marks no commander, a part of one or
    two cards set apart (Moxfield, MTGO) counts as marked when it can lead all other cards."""
    marked = [entry for entry in found.entries if entry.commander]
    main = [entry for entry in found.entries if not entry.commander]
    notes: list[dict[str, str]] = []
    if not marked and not any(entry.commander for entry in found.unread):
        blocks: dict[int, list[Entry]] = defaultdict(list)
        for entry in main:
            blocks[entry.block].append(entry)
        parts = [found.side] if sum(entry.quantity for entry in main) < DECK_SIZE else []
        if len(blocks) > 1:
            parts += [blocks[min(blocks)], blocks[max(blocks)]]
        for part in parts:
            if len(part) > 2 or any(entry.quantity != 1 for entry in part) or not part:
                continue
            rest = [entry for entry in main if entry not in part]
            if _fits([entry.card for entry in part], (entry.card for entry in rest)):
                if part is found.side:
                    found.ignored -= len(part)
                marked, main = part, rest
                names = " + ".join(entry.card.name for entry in part)
                notes.append(
                    {
                        "message": f"Als Commander gelesen, weil abgesetzt: {names}",
                        "message_en": f"Read as commander because it stands apart: {names}",
                    }
                )
                break
    commanders: list[PoolCard] = []
    quantities: Counter[str] = Counter()
    for entry in marked:
        commanders.extend([entry.card] * min(entry.quantity, 3))
    leaders = {card.oracle_id for card in commanders}
    for entry in main:
        quantities[entry.card.oracle_id] += entry.quantity
    for oracle_id in leaders & quantities.keys():
        # Some exports list the commander twice: marked, and once more among the 100 cards.
        if sum(quantities.values()) + len(commanders) > DECK_SIZE:
            quantities[oracle_id] -= 1
    return _Deck(commanders, {key: n for key, n in quantities.items() if n > 0}, notes)


def _commander_problems(index: CardIndex, deck: _Deck) -> list[dict[str, object]]:
    leaders = deck.commanders
    if not leaders:
        others = [index.by_oracle[key] for key in deck.main]
        able = [card for card in others if card.leads and card.playable]
        whole = [card for card in able if _fits([card], others)]
        names = [card.name for card in sorted(whole or able, key=lambda card: card.rank)][:12]
        offer = f" Mögliche Commander in der Liste: {'; '.join(names)}." if names else ""
        offer_en = f" Possible commanders in the list: {'; '.join(names)}." if names else ""
        return [
            _problem(
                "commander",
                None,
                f"Kein Commander gewählt.{offer}",
                f"No commander chosen.{offer_en}",
                candidates=names,
            )
        ]
    if len(leaders) > 2:
        return [
            _problem(
                "commander",
                None,
                f"{len(leaders)} Commander sind zu viele, höchstens zwei sind möglich.",
                f"{len(leaders)} commanders are too many, at most two are possible.",
            )
        ]
    problems: list[dict[str, object]] = []
    pair = len(leaders) == 2 and can_pair(*leaders)
    for card in leaders:
        if not card.leads and not pair:
            why = (
                ("ein Hintergrund braucht einen Commander mit „Choose a Background“")
                if _is_background(card)
                else ("nur legendäre Kreaturen und Karten, die es ausdrücklich dürfen")
            )
            why_en = (
                "a Background needs a commander with “Choose a Background”"
                if _is_background(card)
                else "only legendary creatures and cards that say so can"
            )
            problems.append(
                _problem(
                    "commander",
                    card.name,
                    f"{card.name} kann nicht Commander sein ({why}).",
                    f"{card.name} cannot be a commander ({why_en}).",
                )
            )
    if len(leaders) == 2 and not pair and not problems:
        one, two = leaders
        problems.append(
            _problem(
                "partner",
                two.name,
                f"{one.name} und {two.name} dürfen nicht zusammen Commander sein "
                "(kein passender Partner-Text).",
                f"{one.name} and {two.name} cannot be commanders together "
                "(no matching partner text).",
            )
        )
    return problems


def _card_problems(card: PoolCard, quantity: int, deck: _Deck) -> list[dict[str, object]]:
    name = card.name
    problems: list[dict[str, object]] = []
    if card.legality == "banned":
        problems.append(
            _problem(
                "banned",
                name,
                f"{name} ist in Commander verboten.",
                f"{name} is banned in Commander.",
            )
        )
    elif card.legality != "legal":
        problems.append(
            _problem(
                "not_legal",
                name,
                f"{name} ist in Commander nicht erlaubt.",
                f"{name} is not legal in Commander.",
            )
        )
    elif not card.supported:
        problems.append(
            _problem(
                "unsupported",
                name,
                f"{name} wird von der Spiel-Engine (XMage) hier noch nicht unterstützt.",
                f"{name} is not supported by the game engine (XMage) here yet.",
            )
        )
    limit = copy_limit(card.is_basic, card.oracle_text)
    if limit is not None and quantity > limit:
        problems.append(
            _problem(
                "singleton",
                name,
                f"{name} ist {quantity}-mal im Deck (erlaubt: {limit}).",
                f"{name} is in the deck {quantity} times (allowed: {limit}).",
            )
        )
    if deck.commanders and not deck.identity.issuperset(card.identity):
        special = next(
            (
                leader.name
                for leader in deck.commanders
                if "Rulebreaker" in leader.front_text or _CHOOSES_COLOR.search(leader.front_text)
            ),
            None,
        )
        more = f" Die Sonderregel von {special} kann der Spieltisch noch nicht." if special else ""
        more_en = (
            f" The table does not support the special rule of {special} yet." if special else ""
        )
        inside, outside = _colors(deck.identity), _colors(card.identity)
        problems.append(
            _problem(
                "color_identity",
                name,
                f"{name} ({outside}) passt nicht zu den Farben des Commanders ({inside}).{more}",
                f"{name} ({outside}) is outside the commander's colors ({inside}).{more_en}",
            )
        )
    return problems


def _count_problem(count: int) -> dict[str, object]:
    missing = DECK_SIZE - count
    if missing > 0:
        german = f"Es fehlen noch {missing}" if missing > 1 else "Es fehlt noch 1"
        return _problem(
            "count",
            None,
            f"{german} von {DECK_SIZE} Karten (Commander zählt mit).",
            f"{missing} of {DECK_SIZE} cards still missing (the commander counts).",
        )
    word = "Karte" if missing == -1 else "Karten"
    return _problem(
        "count",
        None,
        f"{-missing} {word} zu viel: {count} statt {DECK_SIZE} (Commander zählt mit).",
        f"{-missing} too many: {count} instead of {DECK_SIZE} (the commander counts).",
    )


def _line_problems(unread: Sequence[Unread]) -> list[dict[str, object]]:
    problems = [
        _problem(
            "unknown",
            item.kept,
            item.message,
            item.message_en,
            line=item.line,
            similar=list(item.similar),
        )
        for item in unread[:MAX_LINE_PROBLEMS]
    ]
    if (rest := len(unread) - MAX_LINE_PROBLEMS) > 0:
        problems.append(
            _problem(
                "unknown",
                None,
                f"{rest} weitere Zeilen wurden nicht gelesen.",
                f"{rest} more lines were not read.",
            )
        )
    return problems


def _gate_problem(deck: _Deck, index: CardIndex) -> dict[str, object] | None:
    """What the runner's own construction gate finds in a deck that passed every check above."""
    rows: list[dict[str, object]] = [
        {"engine_name": card.engine_name, "zone": "commander", "quantity": 1}
        for card in deck.commanders
    ] + [
        {"engine_name": index.by_oracle[key].engine_name, "zone": "main", "quantity": quantity}
        for key, quantity in deck.main.items()
    ]
    found = construction_check(rows)
    if found["status"] == "PASS":
        return None
    kind = {
        "deck_duplicate_card": "singleton",
        "deck_color_identity_violation": "color_identity",
    }.get(str(found["code"]), "unsupported")
    return _problem(
        kind,
        None,
        f"Der Spielstarter lehnt das Deck ab: {found['text']}",
        f"The game starter refuses the deck: {found['message']}",
    )


def _main_cards(index: CardIndex, deck: _Deck) -> list[tuple[PoolCard, int]]:
    return sorted(
        ((index.by_oracle[key], quantity) for key, quantity in deck.main.items()),
        key=lambda item: item[0].key,
    )


def _check(index: CardIndex, text: str, name: str | None) -> tuple[dict[str, object], _Deck]:
    found = read_list(index, text)
    deck = _read_commanders(found)
    count = len(deck.commanders) + sum(deck.main.values())
    problems: list[dict[str, object]] = []
    if not index.available:
        problems.append(
            _problem(
                "unknown",
                None,
                "Im Studio fehlen die öffentlichen Kartendaten; ohne sie ist keine Prüfung möglich.",
                "The public card data is missing in the Studio; nothing can be checked without it.",
            )
        )
    problems += _commander_problems(index, deck)
    if count != DECK_SIZE:
        problems.append(_count_problem(count))
    problems += _line_problems(found.unread)
    main = _main_cards(index, deck)
    leaders = Counter(card.oracle_id for card in deck.commanders)
    for oracle_id, copies in leaders.items():
        total = copies + deck.main.get(oracle_id, 0)
        problems += _card_problems(index.by_oracle[oracle_id], total, deck)
    for card, quantity in main:
        if card.oracle_id not in leaders:
            problems += _card_problems(card, quantity, deck)
    if not problems and (refused := _gate_problem(deck, index)) is not None:
        problems.append(refused)
    title = _title(name) or found.title or _default_name(deck)
    rows = [
        {**card.row(), "qty": quantity, "commander": leads}
        for leads, cards in (
            (True, [(index.by_oracle[key], copies) for key, copies in leaders.items()]),
            (False, main),
        )
        for card, quantity in cards
    ]
    return {
        "ok": not problems,
        "name": title,
        "named": bool(_title(name) or found.title),
        "commanders": [card.name for card in deck.commanders],
        "identity": "".join(color for color in COLORS if color in deck.identity),
        "count": count,
        "cards": rows,
        "problems": problems,
        "text": _canonical_text(deck, main, found.unread),
        "unread": [{"text": item.kept, "commander": item.commander} for item in found.unread],
        "ignored": found.ignored,
        "notes": deck.notes,
    }, deck


def _title(name: str | None) -> str:
    """A deck name on one line, without control characters."""
    plain = "".join(ch if ch.isprintable() else " " for ch in name or "")
    return " ".join(plain.split())[:MAX_NAME_CHARS].strip()


def _default_name(deck: _Deck) -> str:
    return " + ".join(card.front_name for card in deck.commanders[:2])[:MAX_NAME_CHARS] or "Deck"


def _canonical_text(
    deck: _Deck, main: Sequence[tuple[PoolCard, int]], unread: Sequence[Unread]
) -> str:
    """The deck as plain text. Lines that were not read stay in it, so nothing gets lost."""
    lines = ["Commander"]
    lines += [f"{n} {card}" for card, n in Counter(c.name for c in deck.commanders).items()]
    lines += [item.kept for item in unread if item.commander and item.kept]
    lines += ["", "Deck", *(f"{quantity} {card.name}" for card, quantity in main)]
    lines += [item.kept for item in unread if not item.commander and item.kept]
    return "\n".join(lines) + "\n"


def check_text(index: CardIndex, text: str, name: str | None = None) -> dict[str, object]:
    """The construction check of a decklist (``Check`` of the play deck contract)."""
    return _check(index, text, name)[0]


# ---------------------------------------------------------------------------------------------
# storage
# ---------------------------------------------------------------------------------------------


def _path(data_folder: str | Path, deck_id: str) -> Path:
    if not DECK_ID.match(deck_id):
        raise KeyError(deck_id)
    return Path(data_folder) / FOLDER / f"{deck_id}.json"


def _load(path: Path) -> dict[str, str]:
    """One stored deck. A missing file is a ``KeyError``, a damaged one a ``PlayDeckError``."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise KeyError(path.stem) from None
    except (OSError, ValueError):
        raw = None
    if not isinstance(raw, dict) or not all(
        isinstance(raw.get(key), str) for key in ("name", "text", "updated")
    ):
        raise PlayDeckError(
            f"Die Deckdatei {path.stem} ist beschädigt.", f"The deck file {path.stem} is damaged."
        )
    owner = raw.get("owner")
    return {
        "id": path.stem,
        **{key: str(raw[key]) for key in ("name", "text", "updated")},
        "owner": owner if isinstance(owner, str) else "",
    }


def list_decks(
    index: CardIndex,
    data_folder: str | Path,
    *,
    shown: Callable[[str, str], bool] = lambda _deck_id, _owner: True,
) -> list[dict[str, object]]:
    """Every stored deck with its state, the last changed one first. ``shown`` decides by id and
    owner which decks the person who asks may see."""
    decks: list[dict[str, object]] = []
    for path in sorted((Path(data_folder) / FOLDER).glob("pd-*.json")):
        if not DECK_ID.match(path.stem):
            continue
        try:
            stored = _load(path)
            if not shown(path.stem, stored["owner"]):
                continue
            check = check_text(index, stored["text"], stored["name"])
        except KeyError:
            continue  # deleted a moment ago
        except PlayDeckError as error:
            if not shown(path.stem, "?"):
                continue
            decks.append(
                {
                    "id": path.stem,
                    "name": path.stem,
                    "commanders": [],
                    "identity": "",
                    "count": 0,
                    "ok": False,
                    "problems": 1,
                    "updated": "",
                    "image": None,
                    "message": error.message,
                    "message_en": error.message_en,
                }
            )
            continue
        cards = cast(list[dict[str, object]], check["cards"])
        problems = cast(list[dict[str, object]], check["problems"])
        decks.append(
            {
                "id": path.stem,
                "name": stored["name"],
                "commanders": check["commanders"],
                "identity": check["identity"],
                "count": check["count"],
                "ok": check["ok"],
                "problems": len(problems),
                "updated": stored["updated"],
                "image": cards[0]["image"] if cards and cards[0]["commander"] else None,
            }
        )
    decks.sort(key=lambda deck: str(deck["updated"]), reverse=True)
    return decks


def read_deck(
    index: CardIndex,
    data_folder: str | Path,
    deck_id: str,
    *,
    shown: Callable[[str, str], bool] = lambda _deck_id, _owner: True,
) -> dict[str, object]:
    """One stored deck with a fresh check; one that is not ``shown`` counts as unknown."""
    stored = _load(_path(data_folder, deck_id))
    if not shown(deck_id, stored["owner"]):
        raise KeyError(deck_id)
    return {
        **check_text(index, stored["text"], stored["name"]),
        "id": deck_id,
        "name": stored["name"],
        "updated": stored["updated"],
    }


def deck_owner(data_folder: str | Path, deck_id: str) -> str | None:
    """The device a deck was saved from ("" for the host), None for a deck nobody can read."""
    try:
        return _load(_path(data_folder, deck_id))["owner"]
    except (KeyError, PlayDeckError):
        return None


def _decks_of(folder: Path, owner: str) -> int:
    count = 0
    for path in folder.glob("pd-*.json"):
        with contextlib.suppress(KeyError, PlayDeckError):
            count += _load(path)["owner"] == owner
    return count


def save_deck(
    index: CardIndex,
    data_folder: str | Path,
    *,
    name: str,
    text: str,
    deck_id: str | None = None,
    updated: str | None = None,
    guest: str | None = None,
) -> dict[str, object]:
    """Store a deck, also one with problems (a draft). ``updated`` is the state a change was made
    from: when someone else saved the deck in between, nothing is written. ``guest`` names the
    device of a friend, who changes only decks saved from it; the host (None) changes every deck."""
    owner = guest or ""
    check = check_text(index, text, name)
    kept = str(check["text"])
    if len(kept) > MAX_TEXT_CHARS or kept.count("\n") > MAX_LINES:
        raise PlayDeckError("Die Liste ist zu lang.", "The list is too long.")
    folder = Path(data_folder) / FOLDER
    with _write_lock:
        if deck_id is None:
            if sum(1 for _ in folder.glob("pd-*.json")) >= MAX_DECKS:
                raise PlayDeckError(
                    f"Es sind schon {MAX_DECKS} Decks gespeichert. Bitte erst alte löschen.",
                    f"{MAX_DECKS} decks are stored already. Please delete old ones first.",
                )
            if guest is not None and _decks_of(folder, guest) >= MAX_DECKS_PER_GUEST:
                raise PlayDeckError(
                    f"Von diesem Gerät sind schon {MAX_DECKS_PER_GUEST} Decks gespeichert.",
                    f"{MAX_DECKS_PER_GUEST} decks from this device are stored already.",
                )
            deck_id = f"pd-{secrets.token_hex(6)}"
        else:
            stored = _load(_path(data_folder, deck_id))
            if guest is not None and stored["owner"] != guest:
                raise StaleDeckError(
                    "Dieses Deck hat jemand anderes angelegt. Speichere es als Kopie.",
                    "Somebody else made this deck. Save it as a copy.",
                )
            owner = stored["owner"]
            if updated is not None and stored["updated"] != updated:
                raise StaleDeckError(
                    "Das Deck wurde inzwischen woanders geändert. Speichere es als Kopie.",
                    "The deck was changed elsewhere in the meantime. Save it as a copy.",
                )
        stamp = datetime.now(UTC).isoformat(timespec="milliseconds")
        record = {
            "schema": SCHEMA,
            "id": deck_id,
            "name": check["name"],
            "text": check["text"],
            "updated": stamp,
            **({"owner": owner} if owner else {}),
        }
        path = _path(data_folder, deck_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(path, record)
    return {**check, "id": deck_id, "updated": stamp}


def delete_deck(data_folder: str | Path, deck_id: str) -> None:
    with _write_lock:
        try:
            _path(data_folder, deck_id).unlink()
        except FileNotFoundError:
            raise KeyError(deck_id) from None


def snapshot(index: CardIndex, deck_id: str, name: str, text: str) -> dict[str, object]:
    """The deck as the snapshot ``play.load_decks`` reads (the form of ``data/decks/precons``)."""
    check, deck = _check(index, text, name)
    if not check["ok"]:
        problems = cast(list[dict[str, object]], check["problems"])
        first = "; ".join(str(problem["message"]) for problem in problems[:3])
        raise ValueError(f"„{name}“ ist nicht spielbereit: {first}")
    cards = [(card, 1, "commander") for card in deck.commanders]
    cards += [(card, quantity, "main") for card, quantity in _main_cards(index, deck)]
    return {
        "deck_id": deck_id,
        "name": name,
        "commander": {
            "commanders": [card.engine_name for card in deck.commanders],
            "uses_partner": len(deck.commanders) > 1,
            "commander_identity_override": None,
        },
        "cards": [
            {
                "oracle_name": card.engine_name,
                "quantity": quantity,
                "zone": zone,
                "physical_copy_ids": [],
                "notes": None,
            }
            for card, quantity, zone in cards
        ],
    }


def load_snapshot(data_folder: str | Path, deck_id: str) -> dict[str, object]:
    """The snapshot of a stored deck, checked afresh. ``ValueError`` when the deck does not
    exist, is damaged or has a problem."""
    try:
        stored = _load(_path(data_folder, deck_id))
    except KeyError:
        raise ValueError(f"Das Deck {deck_id!r} gibt es nicht.") from None
    store = StudioStore.open(data_folder)
    try:
        return snapshot(card_index(store), deck_id, stored["name"], stored["text"])
    finally:
        store.close()
