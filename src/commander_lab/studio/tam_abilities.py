"""Printed planeswalker abilities from the local public-card catalog, for TAM BUILD."""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal, TypedDict

from .store import DATABASE_NAME, studio_data_dir

Prefix = Literal["", "plus", "minus", "zero"]
_PAGE_SIZE = 40
_SCAN_LIMIT = 2048
# Cap local work and the returned text without inventing truncated ability lines.
_TEXT_LIMIT = 8192
MAX_OFFSET = _SCAN_LIMIT * _TEXT_LIMIT
_LOYALTY = re.compile(r"^(0|[+\N{MINUS SIGN}-](?:[0-9]+|X)):")
_FACE_LAYOUTS = frozenset(
    {"adventure", "battle", "flip", "modal_dfc", "reversible_card", "split", "transform"}
)


class Ability(TypedDict):
    oracle_id: str
    face: str
    prefix: str
    text: str


class Coverage(TypedDict):
    candidate_cards: int
    excluded_legality: int
    omitted_facts: int
    indexed_faces: int
    indexed_lines: int
    scan_limited: bool


class Answer(TypedDict):
    status: Literal["available", "unavailable"]
    source: Literal["local_scryfall_oracle"]
    coverage: Coverage | None
    match_count: int
    offset: int
    previous_offset: int | None
    next_offset: int | None
    rows: list[Ability]


def _unknown(offset: int) -> Answer:
    return {
        "status": "unavailable",
        "source": "local_scryfall_oracle",
        "coverage": None,
        "match_count": 0,
        "offset": offset,
        "previous_offset": None,
        "next_offset": None,
        "rows": [],
    }


def _known_walker_meld_result(oracle_id: object, layout: object, mana_cost: object) -> bool:
    """Urza's combined back is not a deck card despite the catalog's format flag.

    The current schema does not preserve Scryfall's all_parts components. Check
    the exact known result, not all meld cards or all cards with no mana cost.
    """
    absent_cost = mana_cost is None or (isinstance(mana_cost, str) and not mana_cost.strip())
    return oracle_id == "759406d7-44ae-4260-9ef5-3bb2c92f751a" and layout == "meld" and absent_cost


def _planeswalker(type_line: str) -> bool:
    # Not a match if Planeswalker occurs only as a subtype or in another face.
    return "Planeswalker" in type_line.partition("—")[0].split()


def _face_texts(
    name: str | None, kinds: list[str], text: str | None, layout: str
) -> list[tuple[str, str]] | None:
    if not name or not text or "\0" in name or "\0" in text:
        return None
    # Match the separators used by catalog._row. An orphan face or incomplete split is
    # not proof that a loyalty line belongs to the first face. Omit the row instead.
    names = name.split(" // ")
    texts = text.split("\n//\n")
    if (
        len(names) != len(kinds)
        or len(names) != len(texts)
        or not all(item.strip() for item in names + kinds)
        or (layout in _FACE_LAYOUTS and len(names) < 2)
    ):
        return None
    faces = [
        (face, oracle)
        for face, kind, oracle in zip(names, kinds, texts, strict=True)
        if _planeswalker(kind)
    ]
    return faces if all(oracle.strip() for _, oracle in faces) else None


def _searchable(text: str) -> str:
    """Case-folded, with the printed minus sign as the hyphen a keyboard types."""
    return text.casefold().replace("\N{MINUS SIGN}", "-")


def _find(db: sqlite3.Connection, query: str, prefix: Prefix, offset: int) -> Answer:
    records = db.execute(
        """
        SELECT oracle_id, CASE WHEN length(name) <= 256 THEN name END, type_line, layout, commander_legality,
            CASE WHEN length(oracle_text) <= ? THEN oracle_text END, mana_cost
        FROM scryfall_card
        WHERE type_line GLOB '*Planeswalker*'
        ORDER BY name COLLATE NOCASE, oracle_id
        LIMIT ?
        """,
        (_TEXT_LIMIT, _SCAN_LIMIT + 1),
    )
    coverage: Coverage = {
        "candidate_cards": 0,
        "excluded_legality": 0,
        "omitted_facts": 0,
        "indexed_faces": 0,
        "indexed_lines": 0,
        "scan_limited": False,
    }
    phrase = _searchable(query.strip())
    rows: list[Ability] = []
    count = 0
    for index, (oracle_id, name, type_line, layout, legality, oracle, cost) in enumerate(records):
        if index == _SCAN_LIMIT:
            coverage["scan_limited"] = True
            break
        kinds = type_line.split(" // ")
        if not any(_planeswalker(kind) for kind in kinds):
            continue
        coverage["candidate_cards"] += 1
        if legality != "legal" or _known_walker_meld_result(oracle_id, layout, cost):
            coverage["excluded_legality"] += 1
            continue
        faces = _face_texts(name, kinds, oracle, layout)
        if faces is None or not isinstance(oracle_id, str) or not 1 <= len(oracle_id) <= 128:
            coverage["omitted_facts"] += 1
            continue
        coverage["indexed_faces"] += len(faces)
        for face, text in faces:
            for line in text.split("\n"):
                match = _LOYALTY.match(line)
                if match is None or not line[match.end() :].strip():
                    continue
                coverage["indexed_lines"] += 1
                category = {"+": "plus", "0": "zero"}.get(match[1][0], "minus")
                if prefix and prefix != category:
                    continue
                if phrase not in _searchable(face) and phrase not in _searchable(line):
                    continue
                if count >= offset and len(rows) < _PAGE_SIZE:
                    rows.append(
                        {"oracle_id": oracle_id, "face": face, "prefix": category, "text": line}
                    )
                count += 1
    return {
        "status": "available" if coverage["indexed_faces"] else "unavailable",
        "source": "local_scryfall_oracle",
        "coverage": coverage,
        "match_count": count,
        "offset": offset,
        "previous_offset": max(0, offset - _PAGE_SIZE)
        if offset and coverage["indexed_faces"]
        else None,
        "next_offset": offset + _PAGE_SIZE if offset + _PAGE_SIZE < count else None,
        "rows": rows,
    }


def search(directory: str | Path | None, query: str, prefix: Prefix, offset: int) -> Answer:
    try:
        folder = Path(directory).resolve() if directory is not None else studio_data_dir()
    except (OSError, RuntimeError):
        return _unknown(offset)
    path = folder / DATABASE_NAME
    try:
        # The normal StudioStore.open may initialize or migrate; this route never does.
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=1)) as db:
            return _find(db, query, prefix, offset)
    except sqlite3.Error:
        return _unknown(offset)
