"""The file format and loader of the researched playstyles (#2630), ``data/playstyles``.

This module sits below the deck builder and the cut lab: both may import it, it imports neither.
The answer of the page is built by ``playstyles``.

A missing file means no research is stored. A file that does not match the schema fails closed
(``PlaystyleError``).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from functools import lru_cache
from pathlib import Path
from typing import Final, TypedDict

from . import ratings

SCHEMA: Final = "studio-playstyles-1"
FOLDER: Path = Path(__file__).resolve().parents[3] / "data" / "playstyles"
_STATUS: Final = ("read", "snippet_only")
_INFERABLE: Final = ("mulligan", "key_turns")
_STYLE_TEXTS: Final = ("title", "plan", "mulligan", "key_turns", "win_conditions", "weaknesses")
_MONEY: Final = re.compile(r"[€$]\s?\d|\d\s?(?:[€$]|EUR\b|USD\b)")


class PlaystyleError(ValueError):
    """The stored research does not match the schema or the card data."""


class Text(TypedDict):
    de: str
    en: str


class Source(TypedDict):
    id: str
    title: str
    author_or_site: str
    url: str
    published: str | None
    accessed: str
    kind: str
    status: str
    transfer: bool


class CardName(TypedDict):
    oracle_id: str
    name: str


class Recommendation(TypedDict):
    oracle_id: str
    name: str
    task: Text
    why: Text
    cut_hint: Text | None
    cut: CardName | None
    sources: list[str]


class Style(TypedDict):
    id: str
    title: Text
    plan: Text
    mulligan: Text
    key_turns: Text
    win_conditions: Text
    weaknesses: Text
    inferred: list[str]
    sources: list[str]
    recommendations: list[Recommendation]


class Disagreement(TypedDict):
    de: str
    en: str
    sources: list[str]


class Research(TypedDict):
    schema: str
    commander: str
    commander_oracle_id: str
    observed_on: str
    note: Text
    sources: list[Source]
    styles: list[Style]
    disagreements: list[Disagreement]


# -- the file -----------------------------------------------------------------------------------


def _object(value: object, keys: Iterable[str], where: str) -> dict[str, object]:
    """``value`` as an object with exactly ``keys``: an extra field (a price, say) is refused."""
    wanted = set(keys)
    if not isinstance(value, dict) or set(value) != wanted:
        found = sorted(map(str, value)) if isinstance(value, dict) else type(value).__name__
        raise PlaystyleError(f"{where}: expected the fields {sorted(wanted)}, found {found}")
    return value


def _list(value: object, where: str) -> list[object]:
    if not isinstance(value, list):
        raise PlaystyleError(f"{where}: expected a list")
    return value


def _string(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PlaystyleError(f"{where}: expected a text")
    if _MONEY.search(value):
        raise PlaystyleError(f"{where}: amounts of money are not stored here")
    return value


def _text(value: object, where: str) -> Text:
    row = _object(value, ("de", "en"), where)
    return {"de": _string(row["de"], f"{where}.de"), "en": _string(row["en"], f"{where}.en")}


def _references(value: object, known: set[str], where: str) -> list[str]:
    found = [_string(item, where) for item in _list(value, where)]
    unknown = sorted(set(found) - known)
    if unknown:
        raise PlaystyleError(f"{where}: unknown source {unknown}")
    return found


def _unique(values: Sequence[str], where: str) -> None:
    if len(values) != len(set(values)):
        raise PlaystyleError(f"{where}: listed twice")


def _source(value: object, where: str) -> Source:
    row = _object(value, Source.__annotations__, where)
    url = _string(row["url"], f"{where}.url")
    if not url.startswith(("https://", "http://")):
        raise PlaystyleError(f"{where}.url: not a web address")
    status = _string(row["status"], f"{where}.status")
    if status not in _STATUS:
        raise PlaystyleError(f"{where}.status: one of {list(_STATUS)}")
    transfer = row["transfer"]
    if not isinstance(transfer, bool):
        raise PlaystyleError(f"{where}.transfer: true or false")
    published = row["published"]
    return {
        "id": _string(row["id"], f"{where}.id"),
        "title": _string(row["title"], f"{where}.title"),
        "author_or_site": _string(row["author_or_site"], f"{where}.author_or_site"),
        "url": url,
        "published": None if published is None else _string(published, f"{where}.published"),
        "accessed": _string(row["accessed"], f"{where}.accessed"),
        "kind": _string(row["kind"], f"{where}.kind"),
        "status": status,
        "transfer": transfer,
    }


def _card_name(value: object, where: str) -> CardName:
    row = _object(value, CardName.__annotations__, where)
    return {
        "oracle_id": _string(row["oracle_id"], f"{where}.oracle_id"),
        "name": _string(row["name"], f"{where}.name"),
    }


def _recommendation(value: object, known: set[str], where: str) -> Recommendation:
    row = _object(value, Recommendation.__annotations__, where)
    where = f"{where} {row['name']!r}"
    sources = _references(row["sources"], known, f"{where}.sources")
    if not sources:
        raise PlaystyleError(f"{where}: a recommendation names its source")
    hint, cut = row["cut_hint"], row["cut"]
    return {
        "oracle_id": _string(row["oracle_id"], f"{where}.oracle_id"),
        "name": _string(row["name"], f"{where}.name"),
        "task": _text(row["task"], f"{where}.task"),
        "why": _text(row["why"], f"{where}.why"),
        "cut_hint": None if hint is None else _text(hint, f"{where}.cut_hint"),
        "cut": None if cut is None else _card_name(cut, f"{where}.cut"),
        "sources": sources,
    }


def _style(value: object, known: set[str], where: str) -> Style:
    row = _object(value, Style.__annotations__, where)
    where = f"{where} {row['id']!r}"
    texts = {key: _text(row[key], f"{where}.{key}") for key in _STYLE_TEXTS}
    inferred = [_string(item, where) for item in _list(row["inferred"], f"{where}.inferred")]
    if not set(inferred) <= set(_INFERABLE):
        raise PlaystyleError(f"{where}.inferred: only {list(_INFERABLE)}")
    recommendations = [
        _recommendation(item, known, where)
        for item in _list(row["recommendations"], f"{where}.recommendations")
    ]
    _unique([item["oracle_id"] for item in recommendations], f"{where}.recommendations")
    return {
        "id": _string(row["id"], f"{where}.id"),
        "title": texts["title"],
        "plan": texts["plan"],
        "mulligan": texts["mulligan"],
        "key_turns": texts["key_turns"],
        "win_conditions": texts["win_conditions"],
        "weaknesses": texts["weaknesses"],
        "inferred": inferred,
        "sources": _references(row["sources"], known, f"{where}.sources"),
        "recommendations": recommendations,
    }


def parse(value: object) -> Research:
    """The checked content of one research file."""
    row = _object(value, Research.__annotations__, "research")
    if row["schema"] != SCHEMA:
        raise PlaystyleError(f"schema: expected {SCHEMA}")
    sources = [_source(item, "sources") for item in _list(row["sources"], "sources")]
    _unique([item["id"] for item in sources], "sources")
    known = {item["id"] for item in sources}
    styles = [_style(item, known, "style") for item in _list(row["styles"], "styles")]
    _unique([item["id"] for item in styles], "styles")
    disagreements: list[Disagreement] = []
    for item in _list(row["disagreements"], "disagreements"):
        entry = _object(item, Disagreement.__annotations__, "disagreement")
        named = _references(entry["sources"], known, "disagreement.sources")
        if not named:
            raise PlaystyleError("disagreement: a disagreement names its sources")
        disagreements.append(
            {
                "de": _string(entry["de"], "disagreement.de"),
                "en": _string(entry["en"], "disagreement.en"),
                "sources": named,
            }
        )
    return {
        "schema": SCHEMA,
        "commander": _string(row["commander"], "commander"),
        "commander_oracle_id": _string(row["commander_oracle_id"], "commander_oracle_id"),
        "observed_on": _string(row["observed_on"], "observed_on"),
        "note": _text(row["note"], "note"),
        "sources": sources,
        "styles": styles,
        "disagreements": disagreements,
    }


@lru_cache(maxsize=8)
def _read(path: Path, _mtime_ns: int, _size: int) -> Research:
    try:
        return parse(json.loads(path.read_text(encoding="utf-8")))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PlaystyleError(f"{path.name}: not readable JSON") from error


def deck_of(commander: str) -> str | None:
    return next((deck for deck, name in ratings.DECKS.items() if name == commander), None)


def load(commander: str, folder: Path | None = None) -> Research | None:
    """The research of one commander, cached until the file changes; None when none is stored."""
    deck = deck_of(commander)
    if deck is None:
        return None
    path = (folder or FOLDER) / f"{deck}.json"
    try:
        found = path.stat()
    except FileNotFoundError:
        return None
    research = _read(path, found.st_mtime_ns, found.st_size)
    if research["commander"] != commander:
        raise PlaystyleError(f"{path.name}: written for another commander")
    return research


def recommended_oracle_ids(commander_names: Sequence[str]) -> frozenset[str]:
    """Every card any style recommends, so that the purchase pool of BUILD holds it. Broken
    research adds nothing and leaves the deck builder working."""
    if len(commander_names) != 1:
        return frozenset()
    try:
        research = load(commander_names[0])
    except (OSError, ValueError):
        return frozenset()
    if research is None:
        return frozenset()
    return frozenset(
        entry["oracle_id"] for style in research["styles"] for entry in style["recommendations"]
    )
