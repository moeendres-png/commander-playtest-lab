"""Read-only TAM discovery over the existing local Oracle and evidence stores."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, NotRequired, TypedDict
from urllib.parse import urlsplit

from . import tam_finder_evidence as evidence
from .tam_import import OBSERVED_THEME_DATA_CLASS
from .tam_shortlist import VariantView as Scope

Group = Literal["planeswalkers", "lands", "support"]
Facet = Literal["all", "fixing", "guide", "multiplayer", "studied"]
Sort = Literal["name_asc", "name_desc"]
Ownership = Literal["owned", "not_owned", "unknown"]
Relationship = Literal["discussed", "listed_in_example"]
PAGE_SIZE = 20
SCAN_LIMIT = 2048
MAX_QUERY = 120
MAX_GUIDES = 64
MAX_TEXT = 8192

_PLANESWALKER = re.compile(r"\bPlaneswalker\b")
_LAND = re.compile(r"\bLand\b")
_SUPPORT = re.compile(r"\bplaneswalkers?\b|\bproliferate\b", re.I)
_OPPONENTS = re.compile(
    r"\b(?:each opponent|number of opponents|any player['\u2019]s turn)\b", re.I
)
_ANY_COLOR = re.compile(r"add\b[^\n.]{0,55}\bany (?:one )?color\b", re.I)
_TAPPED = re.compile(r"\benters(?: the battlefield)? tapped\b", re.I)
_COLORS = "WUBRG"

# These are type prefilters, not classifications. The card parser below checks its own faces.
_GROUP_SQL = {
    "planeswalkers": "sc.type_line GLOB '*Planeswalker*'",
    "lands": "sc.type_line GLOB '*Land*'",
    "support": (
        "(sc.oracle_text LIKE '%planeswalker%' OR sc.oracle_text LIKE '%proliferate%' "
        "OR sc.oracle_id IN ({guides}))"
    ),
}
_SELECT = (
    "SELECT sc.oracle_id, sc.name, sc.type_line, sc.oracle_text, sc.mana_cost, "
    "sc.produced_mana, s.snapshot_date FROM scryfall_card sc "
    "LEFT JOIN source s ON s.source_id = sc.source_id"
)
_LEGAL = (
    "sc.commander_legality = 'legal' AND length(sc.name) BETWEEN 1 AND 256 "
    "AND length(sc.type_line) BETWEEN 1 AND 256 AND length(sc.oracle_text) <= ?"
)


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


class GuideRecord(TypedDict):
    role: str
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
    facts: list[str]
    produced_colors: list[str]
    guide_notes: list[GuideRecord]


class ListingRow(CardSummary):
    ownership: Ownership
    sample: evidence.Inclusion | None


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


class Detail(CardSummary):
    oracle_text: str
    ownership: Ownership
    inclusion: list[evidence.Inclusion]
    limited: bool


def _https(url: str) -> bool:
    if any(ord(char) < 33 or ord(char) == 127 for char in url):
        return False
    try:
        parsed = urlsplit(url)
        return (
            parsed.scheme == "https"
            and parsed.hostname is not None
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
        )
    except ValueError:
        return False


def _public_guides(records: Sequence[GuideNote]) -> GuideIndex:
    by_card: GuideIndex = {}
    for item in records[:MAX_GUIDES]:
        if not evidence._ORACLE_ID.fullmatch(item.oracle_id):
            continue
        try:
            dated = date.fromisoformat(item.source_date).isoformat() == item.source_date
        except ValueError:
            continue
        if not dated or not _https(item.source_url):
            continue
        if not item.note_en or not item.note_de or not item.scope_en or not item.scope_de:
            continue
        value: GuideRecord = {
            "role": item.role,
            "note_en": item.note_en,
            "note_de": item.note_de,
            "source_title": item.source_title,
            "source_url": item.source_url,
            "source_date": item.source_date,
            "scope_en": item.scope_en,
            "scope_de": item.scope_de,
            "relationship": item.relationship,
            "mechanics_title": item.mechanics_title if _https(item.mechanics_url) else "",
            "mechanics_url": item.mechanics_url if _https(item.mechanics_url) else "",
            "transfer_en": item.transfer_en,
            "transfer_de": item.transfer_de,
        }
        by_card.setdefault((item.oracle_id, item.name), []).append(value)
    return by_card


def _basis(row: tuple[object, ...], guides: GuideIndex) -> tuple[CardSummary, str] | None:
    oracle_id, name, kind, printed, cost, mana, snap = row
    if not (
        isinstance(oracle_id, str)
        and evidence._ORACLE_ID.fullmatch(oracle_id)
        and isinstance(name, str)
        and isinstance(kind, str)
        and isinstance(printed, str)
        and "\0" not in name + kind + printed
    ):
        return None
    kinds = tuple(part.partition("—")[0] for part in kind.split(" // "))
    names = name.split(" // ")
    faces = printed.split("\n//\n")
    if (
        len(kinds) != len(names)
        or len(kinds) != len(faces)
        or any(not name.strip() for name in names)
    ):
        return None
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
    if not groups:
        return None
    # Scryfall's produced_mana can cover restricted modes. Its letters are not a
    # timely colour source or an assurance that all colours are always available.
    colours = [
        colour for colour in _COLORS if len(kinds) == 1 and isinstance(mana, str) and colour in mana
    ]
    facts: list[str] = []
    if land_faces and (len(colours) > 1 or any(_ANY_COLOR.search(t) for _, t in land_faces)):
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
        "facts": facts,
        "produced_colors": colours if land_faces else [],
        "guide_notes": notes,
    }
    return summary, printed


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
) -> Listing:
    ids = tuple(dict.fromkeys(key[0] for key in guides))
    marks = ",".join("?" for _ in ids) or "NULL"
    where = [_LEGAL, "sc.oracle_id != ?", _GROUP_SQL[group].format(guides=marks)]
    params: list[object] = [MAX_TEXT, tam_id, *(ids if group == "support" else ())]
    if query:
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
    if facet == "guide":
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
    examined = 0
    accepted = 0
    limited = False
    sql = (
        _SELECT
        + " WHERE "
        + " AND ".join(where)
        + (
            " ORDER BY sc.name COLLATE NOCASE DESC, sc.oracle_id LIMIT ?"
            if sort == "name_desc"
            else " ORDER BY sc.name COLLATE NOCASE, sc.oracle_id LIMIT ?"
        )
    )
    for raw in db.execute(sql, (*params, SCAN_LIMIT + 1)):
        if examined == SCAN_LIMIT:
            limited = True
            break
        examined += 1
        basis = _basis(raw, guides)
        if basis is None:
            continue
        card, _ = basis
        if group not in card["groups"]:
            continue
        if facet == "fixing" and "fixing" not in card["facts"]:
            continue
        if facet == "multiplayer" and "opponents_text" not in card["facts"]:
            continue
        if facet == "guide" and not any(
            note["relationship"] == "discussed" for note in card["guide_notes"]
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
        if accepted >= offset:
            if len(rows) == PAGE_SIZE:
                return {"rows": rows, "next_offset": accepted, "limited": limited}
            rows.append(
                {**card, "ownership": evidence._ownership(db, card["oracle_id"]), "sample": sample}
            )
        accepted += 1
    return {"rows": rows, "next_offset": None, "limited": limited}


def _card_basis(
    db: sqlite3.Connection, oracle_id: str, tam_id: str, guides: GuideIndex
) -> tuple[CardSummary, str] | None:
    if oracle_id == tam_id or not evidence._ORACLE_ID.fullmatch(oracle_id):
        return None
    raw = db.execute(
        _SELECT + " WHERE " + _LEGAL + " AND sc.oracle_id = ?", (MAX_TEXT, oracle_id)
    ).fetchone()
    return _basis(raw, guides) if raw is not None else None


def card_summary(
    db: sqlite3.Connection, oracle_id: str, tam_id: str, guide_notes: Sequence[GuideNote] = ()
) -> CardSummary | None:
    """Exact classified parent, for an already authorized reader's own snapshot."""
    basis = _card_basis(db, oracle_id, tam_id, _public_guides(guide_notes))
    return basis[0] if basis else None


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
        or facet not in ("all", "fixing", "guide", "multiplayer", "studied")
        or sort not in ("name_asc", "name_desc")
        or type(offset) is not int
        or not 0 <= offset <= SCAN_LIMIT
        or len(query) > MAX_QUERY
        or "\0" in query
    ):
        raise ValueError("invalid discovery query")
    if guide_loader is not None:
        guide_notes = (*guide_notes, *guide_loader(db))
    guides = _public_guides(guide_notes)
    if oracle_id is None:
        answer = _listing(db, group, facet, query.strip(), owned, offset, sort, guides, tam_id)
        if tip_loader is not None and offset == 0:
            answer["tips"] = tip_loader()
        return answer
    basis = _card_basis(db, oracle_id, tam_id, guides)
    if basis is None:
        raise evidence.ScopeError
    card, printed = basis
    lists, lists_limited = evidence._decklists(db, oracle_id, tam_id)
    views, views_limited = evidence._observations(db, oracle_id)
    return {
        **card,
        "oracle_text": printed,
        "ownership": evidence._ownership(db, oracle_id),
        "inclusion": lists + views,
        "limited": lists_limited or views_limited,
    }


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
        raise evidence.ScopeError from error
