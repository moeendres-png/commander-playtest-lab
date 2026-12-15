"""Read-only board. Sealed judgments, separate diagnostics and optional local context.

The input includes no profile preferences. Nothing here writes a score, assigns a
letter grade, or contributes to the usage index or deck selection.
"""

from __future__ import annotations

import json
import sqlite3
from base64 import b64decode
from collections import Counter
from collections.abc import Mapping
from contextlib import closing
from datetime import date
from hashlib import sha256
from pathlib import Path
from typing import TypedDict
from uuid import UUID

from . import curated_snapshot as source
from .decks import color_set
from .images import _parse_keywords, valid_image_url
from .store import DATABASE_NAME, studio_data_dir

COMMANDERS = {"tam": "Tam, the Possibility", "chulane": "Chulane, Teller of Tales"}
CAPSULE_SHA = "d9323649d45c360733be2b23abbfc675c880649bbec59d95b33f4900c5841e00"
MEMBERS = (
    (645943, "a5611908070423a4857f4b8415ed786aec1d2655f812e590844809dd69a3cdaa"),
    (3228224, "2ea7a8edd3cfe9e35be82cb2b5c99653ac2613844f9bbf606df663e6b989910f"),
    (3369102, "10d35c07c8e1f9ab9155769a1f40db0e20e8e6c8eef0dfd813d4355aaf78ca5b"),
    (3375510, "0ed2c297d2cfcc94d9695e35690d5bbc582600cdc614b3d557ebc6707e114609"),
)
BRACKETS = {
    "edhrec_bracket_inclusion:upgraded": "B3",
    "edhrec_bracket_inclusion:optimized": "B4",
    "edhrec_bracket_inclusion:cedh": "B5",
}


class _WorkingJudgment(TypedDict):
    name: str
    land: bool
    role: str
    reason: str
    limit: str | None
    h: int | None
    status: str
    version: str


class _LandControl(TypedDict):
    name: str
    panel: str
    band: str | None


class _OwnedCard(TypedDict):
    name: str
    card_id: str
    owned: bool
    free: int
    type: str | None


class _CardFacts(TypedDict):
    type: str | None
    mana: str | None
    keywords: list[str]
    front: str | None
    back: str | None


class _Observation(TypedDict):
    n: int
    total: int
    date: str | None


class _LocalContext(TypedDict):
    inventory: dict[str, _OwnedCard]
    unresolved: int | None
    facts: dict[str, _CardFacts]
    inclusion: dict[str, dict[str, _Observation]]


def snapshot(deck: str, studio: Path = source.STUDIO) -> dict[str, _WorkingJudgment]:
    """Parse only the canonical bytes. Later whole rows replace, never restore, H."""
    if deck not in COMMANDERS:
        raise ValueError("unsupported commander")
    with (studio / "comparison.jsonl.gz").open("rb") as stream:
        raw = b64decode(source._encoded(stream.read(source.PACKED_SIZE + 1)), validate=True)
    rows: dict[str, _WorkingJudgment] = {}
    start = 0
    for layer, (end, digest) in enumerate(MEMBERS):
        member = raw[start:end]
        start = end
        if sha256(member).hexdigest() != digest:
            raise ValueError("unverified judgment layer")
        for line in member.splitlines():
            item = json.loads(line)
            if item["deck"] != deck:
                continue
            oid = item["oracle_id"]
            prev = rows.get(oid)
            if layer >= 2:
                if (
                    not prev
                    or prev["name"] != item["name"]
                    or (layer == 3 and prev["version"] != "partial1")
                ):
                    raise ValueError("identity changed")
                land = prev["land"]
            else:
                if prev:
                    raise ValueError("duplicate identity")
                land = item["land_lane"]
            hold = item.get("status") == "HOLD"
            h = item["h_working"]
            if (hold and h is not None) or (
                not hold and (type(h) is not int or h % 5 or not 0 <= h <= 100)
            ):
                raise ValueError("invalid working judgment")
            rows[oid] = {
                "name": item["name"],
                "land": land,
                "role": item["role"],
                "reason": item["reason"],
                "limit": item.get("limitations") or item.get("condition"),
                "h": h,
                "status": "hold" if hold else item["review"],
                "version": ("rc2", "rc2", "partial1", "partial2")[layer],
            }
    expected = (
        {"reviewed": 692, "single": 957}
        if deck == "tam"
        else {"reviewed": 620, "single": 5039, "hold": 1}
    )
    if Counter(r["status"] for r in rows.values()) != expected:
        raise ValueError("coverage changed")
    return rows


def land_controls(deck: str, studio: Path = source.STUDIO) -> dict[str, _LandControl]:
    """Historical observations, not card judgments. Prior exposure invalidates C4 freshness."""
    if deck != "tam":
        return {}
    with (studio / "land_review.json").open("rb") as stream:
        raw = stream.read(8192)
    if sha256(raw).hexdigest() != CAPSULE_SHA:
        raise ValueError("unverified calibration capsule")
    result: dict[str, _LandControl] = json.loads(raw)
    return result


def _valid_date(value: object) -> str | None:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        return None


def _inventory(db: sqlite3.Connection, commander: str) -> tuple[dict[str, _OwnedCard], int]:
    """Unique legal deck identities only. No inference from absence, reservations or notes."""
    key = db.execute(
        "SELECT color_identity FROM card_fact WHERE oracle_name=?", (commander,)
    ).fetchall()
    if len(key) != 1 or key[0][0] is None:
        raise ValueError("unknown inventory commander")
    colors = color_set(key[0][0])
    refs = db.execute(
        "SELECT c.oracle_id, c.oracle_name, c.card_id, c.color_identity, c.type_line, "
        "i.owned_lower_bound, i.available_lower_bound, i.quantity_exact "
        "FROM card_fact c JOIN inventory i USING (card_id) WHERE c.commander_legal=1 "
        "AND c.oracle_name <> ?",
        (commander,),
    ).fetchall()
    repeats = Counter(row["oracle_id"] for row in refs)
    inventory: dict[str, _OwnedCard] = {}
    unknown = 0
    for row in refs:
        if row["color_identity"] is None:
            unknown += 1
            continue
        if not color_set(row["color_identity"]) <= colors:
            continue
        oid = row["oracle_id"]
        try:
            if str(UUID(str(oid))) != oid or repeats[oid] != 1:
                raise ValueError
        except ValueError:
            unknown += 1
            continue
        n = row["owned_lower_bound"]
        free = row["available_lower_bound"]
        exact = row["quantity_exact"]
        if (
            type(n) is not int
            or n < 0
            or (n == 0 and exact != 1)
            or type(free) is not int
            or free < 0
            or (exact == 1 and free > n)
        ):
            unknown += 1
            continue
        inventory[oid] = {
            "name": row["oracle_name"],
            "card_id": row["card_id"],
            "owned": n > 0,
            "free": free,
            "type": row["type_line"],
        }
    return inventory, unknown


def _usage(
    db: sqlite3.Connection, commander: str, names: Mapping[str, str]
) -> dict[str, dict[str, _Observation]]:
    """Bracket rows only. A commander-wide EDHREC signal is not an archetype estimate."""
    seen: set[tuple[str, str]] = set()
    observations: dict[str, dict[str, _Observation]] = {}
    for card, signal, n, total, stamp in db.execute(
        "SELECT c.card_name, c.signal, c.numerator, c.denominator, s.snapshot_date "
        "FROM card_signal c JOIN source s USING(source_id) "
        "WHERE c.commander_name=? AND c.signal IN (?,?,?)",
        (commander, *BRACKETS),
    ):
        if card not in names:
            continue
        bracket = BRACKETS[signal]
        card_data = observations.setdefault(names[card], {})
        pair = (card, bracket)
        if pair in seen:
            card_data.pop(bracket, None)
            continue
        seen.add(pair)
        if type(n) is int and type(total) is int and 0 <= n <= total and total > 0:
            card_data[bracket] = {"n": n, "total": total, "date": _valid_date(stamp)}
    return observations


def local_context(db: sqlite3.Connection, deck: str, catalog: Mapping[str, str]) -> _LocalContext:
    commander = COMMANDERS[deck]
    try:
        local, unknown = _inventory(db, commander)
    except ValueError:
        local, unknown = {}, -1
    names = dict(catalog)
    for oid, row in tuple(local.items()):
        if oid in names and row["name"] != names[oid]:
            del local[oid]
            unknown += 1
        elif row["owned"]:
            names[oid] = row["name"]

    facts: dict[str, _CardFacts] = {}
    ids = list(names)
    for start in range(0, len(ids), 400):
        keys = ids[start : start + 400]
        marks = ",".join("?" for _ in keys)
        for oid, name, kind, mana, keywords, front, back in db.execute(
            f"SELECT oracle_id, name, type_line, mana_cost, keywords, image_front, image_back FROM scryfall_card WHERE oracle_id IN ({marks})",
            keys,
        ):
            if names[oid] != name:
                if oid in local:
                    del local[oid]
                    unknown += 1
                continue
            facts[oid] = {
                "type": kind,
                "mana": mana,
                "keywords": [
                    k for k in _parse_keywords(keywords) if k in {"Landfall", "Proliferate"}
                ],
                "front": valid_image_url(front),
                "back": valid_image_url(back),
            }
    occurrences = Counter(names.values())
    specific = {name: oid for oid, name in names.items() if occurrences[name] == 1 and oid in facts}
    return {
        "inventory": {oid: local[oid] for oid in names if oid in local},
        "unresolved": unknown if unknown >= 0 else None,
        "facts": facts,
        "inclusion": _usage(db, commander, specific),
    }


def _inspection(
    db: sqlite3.Connection, deck: str, oid: str, context: _LocalContext
) -> dict[str, object]:
    """Just one eligible, unambiguous collection card from the same verified snapshot."""
    owned = context["inventory"].get(oid)
    if not owned or not owned["owned"]:
        raise KeyError(oid)
    row = db.execute(
        "SELECT oracle_text FROM card_fact WHERE card_id=? AND oracle_id=? AND oracle_name=?",
        (owned["card_id"], oid, owned["name"]),
    ).fetchone()
    if row is None:
        raise KeyError(oid)
    facts = context["facts"].get(oid)
    return {
        "commander": COMMANDERS[deck],
        "oracle_id": oid,
        "card_id": owned["card_id"],
        "name": owned["name"],
        "available": owned["free"],
        "type_line": owned["type"],
        "text": row[0],
        "image_url_front": facts["front"] if facts is not None else None,
        "image_url_back": facts["back"] if facts is not None else None,
        "observations": context["inclusion"].get(oid, {}),
    }


def board(
    deck: str,
    folder: str | Path | None,
    studio: Path = source.STUDIO,
    *,
    inspect: str | None = None,
) -> dict[str, object]:
    scores = snapshot(deck, studio)
    panels: dict[str, _LandControl] | None
    try:
        panels = land_controls(deck, studio)
    except (OSError, ValueError):
        panels = None
    context = None
    try:
        path = (Path(folder) if folder is not None else studio_data_dir()) / DATABASE_NAME
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
        ) as db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN")
            catalog = {oid: row["name"] for oid, row in scores.items()}
            catalog.update({oid: row["name"] for oid, row in (panels or {}).items()})
            context = local_context(db, deck, catalog)
            if inspect is not None:
                return _inspection(db, deck, inspect, context)
    except (sqlite3.Error, OSError, ValueError):
        if inspect is not None:
            raise ValueError("unavailable local card context") from None
        # The verified public catalog still works with a fresh or unreadable local profile.
        pass
    return {
        "deck": deck,
        "commander": COMMANDERS[deck],
        "players": 6,
        "bracket": 3,
        "snapshot": source.BUNDLE_SHA,
        "evidence_only": True,
        "control_status": (
            "not_applicable"
            if deck != "tam"
            else "historical_c4_exposure"
            if panels
            else "unavailable"
        ),
        "scores": scores,
        "controls": panels,
        "context": context,
    }
