"""Researched playstyle recommendations per commander (#2630): the answer of the page.

A recommendation is a proposal (class VORSCHLAG, Owner register E15) taken from guides and public
deck data: an opinion, not a measurement. Nothing here rates, scores or ranks a card: the order is
the order of the file, the card rating is only displayed, and no price or game result is read.
The file format and its loader are in ``playstyle_data``.

The one order this module takes over is the existing cut lab order (``cut_lab``), for the card
that leaves a full deck when the research names none; the answer marks its origin. Every cut is
meant for that one swap alone and is computed again from the list of each request.

A card the card data calls illegal or outside the commander's colours is not offered, and a card
the card data does not know stays unknown.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from typing import Final, TypedDict

from . import builder, cut_lab, playstyle_data, ratings
from ._tam_guide import JSON_TEXT as TAM_PACK_TEXT
from .decks import RevisionCard, color_set
from .playstyle_data import PlaystyleError, Source
from .store import StudioStore

ANSWER_SCHEMA: Final = "studio-recommendations-1"
#: Cards of the cut lab order offered per recommendation; the first one is the preset.
CUT_CHOICES: Final = 3
# A recommendation rests on a guide when a source of one of these kinds was actually read; otherwise
# on deck data only. This is the kind of the source, not a check of what it says about the card.
_GUIDE_KINDS: Final = ("article", "primer")
# Below this many cards (main deck and commander) nothing has to leave for a new card.
_FULL_DECK: Final = 100


# -- the answer ---------------------------------------------------------------------------------


class _Facts(TypedDict):
    """What the store knows about one recommended card."""

    legality: str  # "legal", "not_legal", "off_colour" or "unknown"
    card_id: str | None
    owned: int | None
    free: int | None
    land: bool
    image: str | None
    card_ids: list[str]  # every catalog card that is this card


def _front_is_land(type_line: object) -> bool:
    return "Land" in str(type_line or "").split(" // ")[0]


def _chunks(values: Sequence[str]) -> Iterable[tuple[str, Sequence[str]]]:
    for start in range(0, len(values), 500):
        chunk = values[start : start + 500]
        yield ",".join("?" * len(chunk)), chunk


def _is_unknown(value: object) -> bool:
    return value in (None, "", "unknown")


def _row_legality(row: sqlite3.Row, public: sqlite3.Row | None) -> str:
    """One catalog card, with the three states of the pool counts in ``builder``."""
    if row["commander_legal"] == 1:
        return "legal"
    if row["fact_source"] == "scryfall":
        return "unknown" if public and _is_unknown(public["commander_legality"]) else "not_legal"
    return "unknown" if row["commander_legal"] is None else "not_legal"


def _facts(
    db: sqlite3.Connection, wanted: Mapping[str, str], identity: frozenset[str]
) -> dict[str, _Facts]:
    """``wanted`` maps oracle ids to names: a catalog card without an oracle id is matched by its
    name, as the pool builder does."""
    oracle_ids = sorted(wanted)
    columns = (
        "SELECT c.oracle_id, c.oracle_name, c.card_id, c.color_identity, c.commander_legal, "
        "c.fact_source, c.type_line, c.image_front, i.owned_lower_bound, i.available_lower_bound "
        "FROM card_fact c LEFT JOIN inventory i USING (card_id) "
    )
    public: dict[str, sqlite3.Row] = {}
    catalog: dict[str, list[sqlite3.Row]] = {}
    for marks, chunk in _chunks(oracle_ids):
        for row in db.execute(
            "SELECT oracle_id, color_identity, commander_legality, type_line, image_front "
            f"FROM scryfall_card WHERE oracle_id IN ({marks})",
            chunk,
        ):
            public[str(row["oracle_id"])] = row
        for row in db.execute(
            f"{columns} WHERE c.oracle_id IN ({marks}) ORDER BY c.card_id", chunk
        ):
            catalog.setdefault(str(row["oracle_id"]), []).append(row)
    by_name: dict[str, str] = {}
    for oracle_id, name in wanted.items():
        by_name[name.casefold()] = by_name[name.split(" // ")[0].casefold()] = oracle_id
    for row in db.execute(f"{columns} WHERE c.oracle_id IS NULL ORDER BY c.card_id"):
        matched = by_name.get(str(row["oracle_name"]).casefold())
        if matched is not None:
            catalog.setdefault(matched, []).append(row)

    from .images import valid_image_url

    found: dict[str, _Facts] = {}
    for oracle_id in oracle_ids:
        scry = public.get(oracle_id)
        rows = catalog.get(oracle_id, [])
        first = scry if scry is not None else rows[0] if rows else None
        if first is None:
            found[oracle_id] = {
                "legality": "unknown",
                "card_id": None,
                "owned": None,
                "free": None,
                "land": False,
                "image": None,
                "card_ids": [],
            }
            continue
        states = {_row_legality(row, scry) for row in rows}
        if scry is not None:
            said = scry["commander_legality"]
            states.add(
                "legal" if said == "legal" else "unknown" if _is_unknown(said) else "not_legal"
            )
        colours = color_set(first["color_identity"])
        stock = [row for row in rows if row["owned_lower_bound"] is not None]
        chosen = next((row for row in stock if row["available_lower_bound"] > 0), None)
        if chosen is None:
            chosen = stock[0] if stock else rows[0] if rows else None
        found[oracle_id] = {
            "legality": "not_legal"
            if "not_legal" in states
            else "off_colour"
            if not colours <= identity
            else "unknown"
            if "unknown" in states
            else "legal",
            "card_id": str(chosen["card_id"]) if chosen is not None else f"scryfall:{oracle_id}",
            "owned": sum(int(row["owned_lower_bound"]) for row in stock),
            "free": sum(int(row["available_lower_bound"]) for row in stock),
            "land": _front_is_land(first["type_line"]),
            "image": valid_image_url(first["image_front"]),
            "card_ids": [str(row["card_id"]) for row in rows],
        }
    return found


def _oracle_of(db: sqlite3.Connection, card_ids: Sequence[str]) -> dict[str, str]:
    found = {
        card_id: card_id.removeprefix("scryfall:")
        for card_id in card_ids
        if card_id.startswith("scryfall:")
    }
    for marks, chunk in _chunks([card_id for card_id in card_ids if card_id not in found]):
        for row in db.execute(
            f"SELECT card_id, oracle_id FROM card_fact WHERE card_id IN ({marks})", chunk
        ):
            if row["oracle_id"]:
                found[str(row["card_id"])] = str(row["oracle_id"])
    return found


class CutOrder(TypedDict):
    """The settings of the cut lab page, so that the same order is taken over."""

    locked: Sequence[str]
    rejected: Sequence[str]
    deferred: Sequence[str]
    role_minimums: Mapping[str, int]
    cohort: str


class _Candidate(TypedDict):
    card_id: str
    oracle_id: str
    name: str
    land: bool


def _cut_candidates(
    store: StudioStore, cards: Sequence[RevisionCard], order: CutOrder
) -> list[_Candidate]:
    """The nonbasic main-deck cards in the order of the cut lab, unchanged."""
    answer = cut_lab.cut_suggestions(
        store,
        cards,
        locked=order["locked"],
        rejected=order["rejected"],
        deferred=order["deferred"],
        role_minimums=order["role_minimums"],
        cohort=order["cohort"],
    )
    found = answer["suggestions"]
    rows = found if isinstance(found, list) else []
    oracle = _oracle_of(store.connection, [str(row["card_id"]) for row in rows])
    return [
        {
            "card_id": str(row["card_id"]),
            "oracle_id": oracle.get(str(row["card_id"]), ""),
            "name": str(row["name"]),
            "land": row["lands_delta"] != 0,
        }
        for row in rows
    ]


def _tam_pack_names() -> frozenset[str]:
    """Cards the Tam guide pack already writes about: the page links there, nothing is copied."""
    cards = json.loads(TAM_PACK_TEXT).get("cards", [])
    return frozenset(str(card["oracle_name"]) for card in cards)


def _basis(sources: Iterable[Source]) -> str:
    guide = any(item["kind"] in _GUIDE_KINDS and item["status"] == "read" for item in sources)
    return "guide" if guide else "deck_data"


def recommendations(
    store: StudioStore,
    commander: str,
    cards: Sequence[RevisionCard],
    *,
    order: CutOrder,
    players: int = ratings.ANCHOR_PLAYERS,
) -> dict[str, object]:
    """The stored research of ``commander`` against one deck list. Raises KeyError for a
    commander the store does not know and PlaystyleError for research that does not fit."""
    identity, commander_ids = builder.commander_identity(store, [commander])
    research = playstyle_data.load(commander)
    if research is None:
        return {"schema": ANSWER_SCHEMA, "commander": commander, "stored": False, "styles": []}
    db = store.connection
    commander_oracle = _oracle_of(db, commander_ids).get(commander_ids[0])
    if commander_oracle is not None and commander_oracle != research["commander_oracle_id"]:
        raise PlaystyleError("commander_oracle_id does not name this commander")

    known: dict[str, ratings.Rating] = {}
    rating_unavailable = False
    deck = playstyle_data.deck_of(commander)
    if deck is not None:
        try:
            known = dict(ratings.load(deck).ratings)
        except (OSError, ValueError):
            rating_unavailable = True

    wanted: dict[str, str] = {}
    for style in research["styles"]:
        for entry in style["recommendations"]:
            wanted[entry["oracle_id"]] = entry["name"]
            if entry["cut"] is not None:
                wanted[entry["cut"]["oracle_id"]] = entry["cut"]["name"]
    facts = _facts(db, wanted, identity)

    oracle = _oracle_of(db, [card.card_id for card in cards])
    for oracle_id, known_card in facts.items():
        for card_id in known_card["card_ids"]:
            oracle.setdefault(card_id, oracle_id)
    in_deck: set[str] = set()
    main: dict[str, list[str]] = {}
    for card in cards:
        found = oracle.get(card.card_id)
        if found is None:
            continue
        in_deck.add(found)
        if card.zone == "main":
            main.setdefault(found, []).append(card.card_id)
    kept = {*order["locked"], *order["rejected"]}  # "do not cut this", said on the cut lab page
    sources = {item["id"]: item for item in research["sources"]}
    tam_pack = _tam_pack_names() if deck == "tam" else frozenset()
    full = sum(card.quantity for card in cards if card.zone in ("main", "commander")) >= _FULL_DECK
    candidates: list[_Candidate] | None = None

    styles: list[dict[str, object]] = []
    for style in research["styles"]:
        recommended = {entry["oracle_id"] for entry in style["recommendations"]}
        recommended_names = {entry["name"].casefold() for entry in style["recommendations"]}
        rows: list[dict[str, object]] = []
        refused: list[dict[str, str]] = []
        for entry in style["recommendations"]:
            oracle_id = entry["oracle_id"]
            fact = facts[oracle_id]
            if fact["legality"] in ("not_legal", "off_colour"):
                refused.append(
                    {"oracle_id": oracle_id, "name": entry["name"], "reason": fact["legality"]}
                )
                continue
            held = oracle_id in in_deck
            cuts: list[dict[str, str]] = []
            named = entry["cut"]
            if held or fact["legality"] != "legal":
                pass
            elif named is not None:
                copies = main.get(named["oracle_id"], [])
                if copies and not kept.intersection(copies):
                    cuts.append(
                        {
                            "card_id": copies[0],
                            "oracle_id": named["oracle_id"],
                            "name": named["name"],
                            "origin": "guide",
                        }
                    )
            elif full:
                if candidates is None:
                    candidates = _cut_candidates(store, cards, order)
                for item in candidates:
                    if (
                        item["land"] == fact["land"]
                        and item["oracle_id"] not in recommended
                        and item["oracle_id"] != research["commander_oracle_id"]
                        and item["name"].casefold() not in recommended_names
                    ):
                        cuts.append(
                            {
                                "card_id": item["card_id"],
                                "oracle_id": item["oracle_id"],
                                "name": item["name"],
                                "origin": "cut_lab",
                            }
                        )
                        if len(cuts) == CUT_CHOICES:
                            break
            rating = known.get(oracle_id)
            value = None if rating is None else ratings.value_at(rating, players)
            owned = fact["owned"]
            rows.append(
                {
                    "oracle_id": oracle_id,
                    "name": entry["name"],
                    "card_id": fact["card_id"],
                    "task": entry["task"],
                    "why": entry["why"],
                    "cut_hint": entry["cut_hint"],
                    "cut": cuts[0] if cuts else None,
                    "cut_choices": cuts,
                    "sources": entry["sources"],
                    "basis": _basis(sources[source] for source in entry["sources"]),
                    "in_deck": held,
                    "owned": owned,
                    "free": fact["free"],
                    "source": None if owned is None else "own" if owned > 0 else "purchase",
                    "legality": fact["legality"],
                    "rating": None
                    if value is None
                    else {"value": value, "tier": ratings.tier_of(value), "players": players},
                    "image": fact["image"],
                    "tam_note": entry["name"] in tam_pack,
                }
            )
        styles.append({**style, "recommendations": rows, "refused": refused})
    return {
        "schema": ANSWER_SCHEMA,
        "commander": commander,
        "stored": True,
        "observed_on": research["observed_on"],
        "note": research["note"],
        "sources": research["sources"],
        "disagreements": research["disagreements"],
        "rating_unavailable": rating_unavailable,
        "styles": styles,
    }
