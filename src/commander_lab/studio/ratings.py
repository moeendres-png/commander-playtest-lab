"""Card ratings of the two commanders, read straight from ``data/ratings`` in the repository.

One reading per card and commander, all by the same written guide (``data/ratings/leitfaden``):
``h`` is the value 0..100 in steps of five at six players, ``d4`` and ``d8`` say how far it moves
at four and eight players. A later block replaces an earlier reading of the same card; the earlier
line stays in its file as the previous version.

A card without a reading is either sorted out (``aussortiert.jsonl``: an older working value of at
most 55, so single good cards may be among them, see ``data/ratings/README.md``) or simply not read
yet. Neither has a value and neither is a zero. Nothing here knows prices, ownership, usage or simulation results.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Final
from uuid import UUID

DECKS: Final[Mapping[str, str]] = {
    "chulane": "Chulane, Teller of Tales",
    "tam": "Tam, the Possibility",
}
PLAYERS: Final = (4, 5, 6, 7, 8)
ANCHOR_PLAYERS: Final = 6
MAX_DELTA: Final = 15
PARTS: Final = 5
DATA_DIR: Final = Path(__file__).resolve().parents[3] / "data" / "ratings"
MANIFEST: Final = "manifest.json"
TIERS: Final[tuple[tuple[str, int], ...]] = (
    ("S", 90),
    ("A", 75),
    ("B", 60),
    ("C", 45),
    ("D", 25),
    ("F", 0),
)
ROLES: Final[Mapping[str, str]] = {
    "ramp": "Beschleunigung",
    "fixing": "Farbquelle",
    "land": "Land",
    "kartenvorteil": "Kartenvorteil",
    "suche": "Suche",
    "entfernung": "Entfernung",
    "massenentfernung": "Massenentfernung",
    "konter": "Konter",
    "schutz": "Schutz",
    "bounce": "Zurück auf die Hand",
    "landfall": "Landfall",
    "planeswalker": "Planeswalker",
    "motor": "Motor",
    "token": "Spielsteine",
    "abschluss": "Abschluss",
    "rueckholung": "Rückholung",
    "stoerung": "Störung",
    "koerper": "Kreatur ohne Aufgabe",
    "sonstiges": "Sonstiges",
}
ROLES_EN: Final[Mapping[str, str]] = {
    "ramp": "Ramp",
    "fixing": "Color fixing",
    "land": "Land",
    "kartenvorteil": "Card advantage",
    "suche": "Tutor",
    "entfernung": "Removal",
    "massenentfernung": "Board wipe",
    "konter": "Counterspell",
    "schutz": "Protection",
    "bounce": "Bounce",
    "landfall": "Landfall",
    "planeswalker": "Planeswalker",
    "motor": "Engine",
    "token": "Tokens",
    "abschluss": "Finisher",
    "rueckholung": "Recursion",
    "stoerung": "Disruption",
    "koerper": "Body without role",
    "sonstiges": "Other",
}
CONFIDENCES: Final[Mapping[str, str]] = {"s": "sicher", "m": "mittel", "u": "unsicher"}
_BLOCK_NAME: Final = re.compile(r"\d{8}-[a-z0-9-]+\.jsonl")


@dataclass(frozen=True, slots=True)
class Rating:
    """One reading of one card for one commander."""

    oracle_id: str
    name: str
    h: int
    d4: int
    d8: int
    role: str
    confidence: str
    reason: str
    block: str = ""
    second_role: str = ""
    parts: tuple[float, ...] = ()

    @property
    def date(self) -> str:
        return f"{self.block[:4]}-{self.block[4:6]}-{self.block[6:8]}" if self.block else ""


@dataclass(frozen=True, slots=True)
class RatingSet:
    """Everything the repository says about one commander."""

    deck: str
    ratings: Mapping[str, Rating]
    sorted_out: Mapping[str, str]


def _oracle_id(raw: object) -> str:
    if not isinstance(raw, str) or str(UUID(raw)) != raw:
        raise ValueError(f"invalid oracle_id: {raw!r}")
    return raw


def _step(raw: object, low: int, high: int, field: str) -> int:
    if type(raw) is not int or not low <= raw <= high or raw % 5:
        raise ValueError(f"{field} must be a multiple of 5 in [{low}, {high}], got {raw!r}")
    return raw


def _text(raw: object, field: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"{field} must be a non-empty text")
    return raw


def _parts(raw: object) -> tuple[float, ...]:
    """The five marks of a reading by task: 0 to 4 each, halves from the mean of two readings."""
    marks = tuple(raw) if isinstance(raw, list) else ()
    if len(marks) != PARTS or any(
        type(m) not in (int, float) or not 0 <= m <= 4 or m * 2 % 1 for m in marks
    ):
        raise ValueError(f"parts must be {PARTS} marks from 0 to 4 in halves, got {raw!r}")
    return marks


def parse_rating(raw: Mapping[str, object], block: str = "") -> Rating:
    """Validate one line; an unknown field, role or value is an error, never a default.

    ``second_role`` (may be empty) and ``parts`` come together, in readings by task only."""
    fields = {"oracle_id", "name", "h", "d4", "d8", "role", "confidence", "reason"}
    by_task = "parts" in raw
    if set(raw) != fields | ({"second_role", "parts"} if by_task else set()):
        raise ValueError(f"unexpected rating fields: {sorted(raw)}")
    second_role = raw.get("second_role", "")
    if not isinstance(second_role, str) or (second_role and second_role not in ROLES):
        raise ValueError(f"unknown second role: {second_role!r}")
    role, confidence = _text(raw["role"], "role"), _text(raw["confidence"], "confidence")
    if role not in ROLES or confidence not in CONFIDENCES:
        raise ValueError(f"unknown role or confidence: {role!r}, {confidence!r}")
    return Rating(
        oracle_id=_oracle_id(raw["oracle_id"]),
        name=_text(raw["name"], "name"),
        h=_step(raw["h"], 0, 100, "h"),
        d4=_step(raw["d4"], -MAX_DELTA, MAX_DELTA, "d4"),
        d8=_step(raw["d8"], -MAX_DELTA, MAX_DELTA, "d8"),
        role=role,
        confidence=confidence,
        reason=_text(raw["reason"], "reason"),
        block=block,
        second_role=second_role,
        parts=_parts(raw["parts"]) if by_task else (),
    )


def tier_of(value: int) -> str:
    """Tier of one value; the same bands for both commanders and every player count."""
    if not 0 <= value <= 100:
        raise ValueError(f"value out of range: {value}")
    return next(tier for tier, low in TIERS if value >= low)


def value_at(rating: Rating, players: int) -> int:
    """Value at a table size: read at 4, 6 and 8 players, halfway at 5 and 7."""
    if players not in PLAYERS:
        raise ValueError(f"players must be one of {PLAYERS}")
    delta = {4: rating.d4, 5: rating.d4 / 2, 6: 0, 7: rating.d8 / 2, 8: rating.d8}[players]
    return max(0, min(100, math.floor(rating.h + delta + 0.5)))


def _lines(path: Path) -> Iterator[Mapping[str, object]]:
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError(f"{path.name}:{number}: not an object")
        yield row


def block_files(deck: str, folder: Path = DATA_DIR) -> list[Path]:
    """The reading blocks of a commander, oldest first."""
    files = sorted((folder / deck).glob("[0-9]*.jsonl"))
    for path in files:
        if not _BLOCK_NAME.fullmatch(path.name):
            raise ValueError(f"invalid block name: {path.name}")
    return files


def check_new_block(deck: str, name: str, folder: Path = DATA_DIR) -> None:
    """Refuse a new block that the loader would reject or would not let replace older readings."""
    file_name = f"{name}.jsonl"
    if not _BLOCK_NAME.fullmatch(file_name):
        raise ValueError(f"invalid block name (YYYYMMDD-short-name, lower case): {name!r}")
    newer = [path.stem for path in block_files(deck, folder) if path.name >= file_name]
    if newer:
        raise ValueError(f"block name {name!r} must sort after every block; last is {newer[-1]!r}")


def file_entry(path: Path) -> dict[str, object]:
    """Manifest entry of one data file (line endings normalized, so checkouts agree)."""
    content = path.read_bytes().replace(b"\r\n", b"\n")
    return {"lines": content.count(b"\n"), "sha256": hashlib.sha256(content).hexdigest()}


def _check_manifest(deck: str, folder: Path) -> None:
    manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    listed = {name: entry for name, entry in manifest["files"].items() if name.startswith(deck)}
    present = {f"{deck}/{path.name}": path for path in (folder / deck).glob("*.jsonl")}
    if set(listed) != set(present):
        raise ValueError(f"rating files differ from manifest: {set(listed) ^ set(present)}")
    for name, path in present.items():
        entry = file_entry(path)
        if {key: listed[name].get(key) for key in entry} != entry:
            raise ValueError(f"rating file changed without its manifest entry: {name}")


@lru_cache(maxsize=8)
def _load(deck: str, folder: Path, _stamp: tuple[tuple[str, int, int], ...]) -> RatingSet:
    _check_manifest(deck, folder)
    ratings: dict[str, Rating] = {}
    for path in block_files(deck, folder):
        seen: set[str] = set()
        for row in _lines(path):
            rating = parse_rating(row, path.stem)
            if rating.oracle_id in seen:
                raise ValueError(f"{path.name}: {rating.name} appears twice")
            seen.add(rating.oracle_id)
            ratings[rating.oracle_id] = rating
    out = folder / deck / "aussortiert.jsonl"
    sorted_out = (
        {_oracle_id(row["oracle_id"]): _text(row["name"], "name") for row in _lines(out)}
        if out.is_file()
        else {}
    )
    # A reading always wins over the rough sorting.
    return RatingSet(deck, ratings, {k: v for k, v in sorted_out.items() if k not in ratings})


def load(deck: str, folder: Path = DATA_DIR) -> RatingSet:
    """Ratings of one commander; cached until a file changes, fail closed on broken data.

    Raises OSError for a missing file and ValueError for changed or malformed data."""
    if deck not in DECKS:
        raise ValueError(f"unsupported commander: {deck!r}")
    paths = [folder / MANIFEST, *sorted((folder / deck).glob("*.jsonl"))]
    stamp = tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths)
    try:
        return _load(deck, folder, stamp)
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError(f"malformed rating data: {error!r}") from error
