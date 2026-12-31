"""The tier list: ratings from the repository joined with the local collection and card data.

The value of a card alone decides its tier (``ratings.tier_of``). Ownership, the budget filter and
the usage counts stand beside it and never change it. A fresh Studio without any imported data
still shows every rating; it only lacks card images, types and ownership until it has a store.
"""

from __future__ import annotations

import gzip
import json
import sqlite3
import threading
from collections import Counter, OrderedDict
from collections.abc import Mapping, Sequence
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Final

from . import ratings
from .finder_pool_core import (
    COMMANDER_IDENTITIES,
    COMMANDERS,
    POOL_STATUS_UNCLASSIFIED,
    _existing_tables,
    classify_store_pool,
    load_local_pool_overlay,
)
from .images import valid_image_url
from .store import DATABASE_NAME, studio_data_dir

USAGE_SIGNALS: Final = {
    "edhrec_bracket_inclusion:upgraded": "B3",
    "edhrec_bracket_inclusion:optimized": "B4",
    "edhrec_bracket_inclusion:cedh": "B5",
}
STATUS_RATED: Final = "rated"
STATUS_SORTED_OUT: Final = "sorted_out"
STATUS_OPEN: Final = "open"
_DECK_OF: Final = {name: deck for deck, name in COMMANDERS.items()}
_MOTOR_LABELS: Final[tuple[tuple[str, str], ...]] = (
    ("With 2-3 walkers", "Mit 2-3 Planeswalkern"),
    ("Without Tam", "Ohne Tam"),
    ("Speed", "Wirkt sofort/später"),
    ("Repeatable", "Bleibt liegen, jede Runde"),
    ("Cost", "Kosten"),
)
_PROTECTION_LABELS: Final[tuple[tuple[str, str], ...]] = (
    ("Protects walkers", "Schützt Planeswalker"),
    ("Holds vs. 5 foes", "Hält gegen fünf Gegner"),
    ("Duration", "Dauerhaft/wiederholt"),
    ("Setup-free", "Rechtzeitig, wenig Aufbau"),
    ("Cost", "Kosten"),
)
_INTERACTION_LABELS: Final[tuple[tuple[str, str], ...]] = (
    ("Target breadth", "Trifft viele Arten"),
    ("Speed", "Tempo, sofort"),
    ("Finality", "Endgültigkeit"),
    ("Extra value", "Zusatznutzen/mehrere Ziele"),
    ("Cost", "Kosten"),
)
_MANA_LABELS: Final[tuple[tuple[str, str], ...]] = (
    ("Color coverage", "Farben von fünf"),
    ("Early / untapped", "Früh nutzbar, ungetappt"),
    ("Resilience", "Zuverlässig, überlebt Wipes"),
    ("Extra mana/value", "Zusatznutzen, >1 Mana"),
    ("Cost / drawbacks", "Kosten, Nachteile"),
)
_CARD_LABELS: Final[tuple[tuple[str, str], ...]] = (
    ("Card quantity/quality", "Menge/Qualität"),
    ("Finds walkers/engines", "Findet Walker/Motoren"),
    ("Immediate", "Wirkt sofort"),
    ("Repeatable", "Wiederholbar"),
    ("Cost", "Kosten"),
)
PART_LABELS: Final[dict[str, tuple[tuple[str, str], ...]]] = {
    "planeswalker": (
        ("Turn-1 impact", "Wirkung sofort"),
        ("Self-protection", "Hält sich am Leben"),
        ("Ongoing value", "Nutzen je Runde"),
        ("Proliferate gain", "Gewinn durch Vermehren"),
        ("Cost", "Kosten"),
    ),
    "motor": _MOTOR_LABELS,
    "token": _MOTOR_LABELS,
    "landfall": _MOTOR_LABELS,
    "koerper": _MOTOR_LABELS,
    "sonstiges": _MOTOR_LABELS,
    "schutz": _PROTECTION_LABELS,
    "stoerung": _PROTECTION_LABELS,
    "massenentfernung": (
        ("Spares own walkers", "Verschont eigene Walker"),
        ("Clears threats", "Räumt Gefährliches weg"),
        ("From behind", "Hilft sofort im Rückstand"),
        ("Flexibility", "Wahl/Zusatznutzen"),
        ("Cost", "Kosten"),
    ),
    "entfernung": _INTERACTION_LABELS,
    "konter": _INTERACTION_LABELS,
    "bounce": _INTERACTION_LABELS,
    "ramp": _MANA_LABELS,
    "fixing": _MANA_LABELS,
    "land": _MANA_LABELS,
    "kartenvorteil": _CARD_LABELS,
    "suche": _CARD_LABELS,
    "rueckholung": _CARD_LABELS,
    "abschluss": (
        ("Wins whole table", "Gewinnt gegen den Tisch"),
        ("Low setup", "Wenig Vorbereitung"),
        ("Walker synergy", "Passt zu Planeswalkern"),
        ("Hard to stop", "Schwer aufzuhalten"),
        ("Cost", "Kosten"),
    ),
}


def _role_ranks(known: ratings.RatingSet, players: int) -> dict[str, tuple[int, int]]:
    """Standard competition rank within each primary role at this table size."""
    grouped: dict[str, list[tuple[str, int]]] = {}
    for oracle_id, rating in known.ratings.items():
        grouped.setdefault(rating.role, []).append((oracle_id, ratings.value_at(rating, players)))
    ranks: dict[str, tuple[int, int]] = {}
    for items in grouped.values():
        items.sort(key=lambda pair: -pair[1])
        total = len(items)
        rank = 0
        previous: int | None = None
        for index, (oracle_id, value) in enumerate(items, 1):
            if value != previous:
                rank = index
                previous = value
            ranks[oracle_id] = (rank, total)
    return ranks


def _usage(db: sqlite3.Connection, commander: str) -> dict[str, dict[str, object]]:
    """Counted decks per card name and reference bracket; an ambiguous count is left out."""
    if not {"card_signal", "source"} <= _existing_tables(db):
        return {}
    marks = ",".join("?" * len(USAGE_SIGNALS))
    found: dict[str, dict[str, object]] = {}
    seen: set[tuple[str, str]] = set()
    for name, signal, n, total, stamp in db.execute(
        "SELECT c.card_name, c.signal, c.numerator, c.denominator, s.snapshot_date "
        "FROM card_signal c JOIN source s USING(source_id) "
        f"WHERE c.commander_name=? AND c.signal IN ({marks})",
        (commander, *USAGE_SIGNALS),
    ):
        key = (str(name), USAGE_SIGNALS[signal])
        counts = found.setdefault(key[0], {})
        if key in seen:
            counts.pop(key[1], None)
            continue
        seen.add(key)
        if type(n) is int and type(total) is int and 0 <= n <= total and total > 0:
            try:
                day = date.fromisoformat(str(stamp)[:10]).isoformat()
            except ValueError:
                day = None
            counts[key[1]] = {"n": n, "total": total, "date": day}
    return found


def _local(
    deck: str, folder: Path
) -> tuple[dict[str, dict[str, object]], dict[str, dict[str, object]], bool]:
    """Card facts and ownership by oracle id, usage by name, and whether a collection exists."""
    path = folder / DATABASE_NAME
    if not path.is_file():
        return {}, {}, False
    overlay, _ = load_local_pool_overlay(folder, deck)
    uri = path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        cards = classify_store_pool(db, deck, overlay=overlay)
        return cards, _usage(db, COMMANDERS[deck]), "inventory" in _existing_tables(db)


def owned_card(deck: str, oracle_id: str, folder: str | Path | None = None) -> dict[str, object]:
    """One collection card for the "add to deck" link; KeyError unless it is exactly one."""
    data_dir = Path(folder) if folder is not None else studio_data_dir()
    path = data_dir / DATABASE_NAME
    if not path.is_file():
        raise KeyError(oracle_id)
    commander = COMMANDERS[deck]
    uri = path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
        db.execute("BEGIN")
        rows = db.execute(
            "SELECT c.card_id, c.oracle_name, c.color_identity, c.type_line, c.oracle_text, "
            "i.owned_lower_bound, i.available_lower_bound "
            "FROM card_fact c JOIN inventory i USING (card_id) "
            "WHERE c.oracle_id = ? AND c.commander_legal = 1 AND c.oracle_name <> ?",
            (oracle_id, commander),
        ).fetchall()
        if len(rows) != 1:
            raise KeyError(oracle_id)
        card_id, name, identity, type_line, text, owned, free = rows[0]
        if (
            identity is None
            or not {c for c in str(identity) if c in "WUBRG"} <= COMMANDER_IDENTITIES[deck]
            or type(owned) is not int
            or owned <= 0
            or type(free) is not int
            or not 0 <= free <= owned
        ):
            raise KeyError(oracle_id)
        front = back = None
        if "scryfall_card" in _existing_tables(db):
            images = db.execute(
                "SELECT image_front, image_back FROM scryfall_card WHERE oracle_id = ?",
                (oracle_id,),
            ).fetchone()
            if images:
                front, back = valid_image_url(images[0]), valid_image_url(images[1])
        observations = _usage(db, commander).get(str(name), {})
    return {
        "commander": commander,
        "oracle_id": oracle_id,
        "card_id": card_id,
        "name": name,
        "available": free,
        "type_line": type_line,
        "text": text,
        "image_url_front": front,
        "image_url_back": back,
        "observations": observations,
    }


def rating_fields(
    rating: ratings.Rating | None,
    sorted_out: bool,
    players: int,
    *,
    role_rank: int | None = None,
    role_total: int | None = None,
) -> dict[str, object]:
    """What a page shows about one card; without a reading there is no value and no tier."""
    if rating is None:
        return {
            "status": STATUS_SORTED_OUT if sorted_out else STATUS_OPEN,
            "h": None,
            "h6": None,
            "d4": None,
            "d8": None,
            "tier": None,
            "role": None,
            "second_role": None,
            "parts": [],
            "role_rank": None,
            "role_total": None,
            "confidence": None,
            "reason": "",
            "date": None,
        }
    value = ratings.value_at(rating, players)
    return {
        "status": STATUS_RATED,
        "h": value,
        "h6": rating.h,
        "d4": rating.d4,
        "d8": rating.d8,
        "tier": ratings.tier_of(value),
        "role": rating.role,
        "second_role": rating.second_role or None,
        "parts": list(rating.parts) if rating.parts else [],
        "role_rank": role_rank,
        "role_total": role_total,
        "confidence": rating.confidence,
        "reason": rating.reason,
        "date": rating.date,
    }


def board(
    deck: str, players: int = ratings.ANCHOR_PLAYERS, folder: str | Path | None = None
) -> dict[str, object]:
    """Every card of the commander's pool with its tier at this table size."""
    if players not in ratings.PLAYERS:
        raise ValueError(f"players must be one of {ratings.PLAYERS}")
    known = ratings.load(deck)
    ranks = _role_ranks(known, players)
    by_task = bool(known.ratings) and all(bool(r.parts) for r in known.ratings.values())
    data_dir = Path(folder) if folder is not None else studio_data_dir()
    cards, usage, has_collection = _local(deck, data_dir)
    rows: list[dict[str, object]] = []
    for oracle_id in set(known.ratings) | set(known.sorted_out) | set(cards):
        rating = known.ratings.get(oracle_id)
        card = cards.get(oracle_id, {})
        name = rating.name if rating else known.sorted_out.get(oracle_id) or str(card["name"])
        type_line = str(card.get("type_line") or "")
        role_rank, role_total = ranks.get(oracle_id, (None, None))
        rows.append(
            {
                "oracle_id": oracle_id,
                "name": name,
                **rating_fields(
                    rating,
                    oracle_id in known.sorted_out,
                    players,
                    role_rank=role_rank,
                    role_total=role_total,
                ),
                "card_id": card.get("card_id"),
                "type_line": type_line,
                "mana_cost": card.get("mana_cost") or "",
                # Without card data the type is unknown: a role such as "fixing" is not a type.
                "land": bool(card["land"]) if card else None,
                "pool_status": card.get("pool_status") or POOL_STATUS_UNCLASSIFIED,
                "owned": bool(card.get("owned")),
                "free": card.get("free") or 0,
                "reserved": card.get("reserved") or 0,
                "image_front": card.get("image_url_front"),
                "image_back": card.get("image_url_back"),
                "usage": usage.get(name, {}),
            }
        )
    rows.sort(key=lambda row: (str(row["name"]).casefold(), str(row["oracle_id"])))
    status = Counter(str(row["status"]) for row in rows)
    return {
        "deck": deck,
        "commander": COMMANDERS[deck],
        "players": players,
        "roles": dict(ratings.ROLES),
        "roles_en": dict(ratings.ROLES_EN),
        "by_task": by_task,
        "part_labels": (
            {k: [{"en": en, "de": de} for en, de in v] for k, v in PART_LABELS.items()}
            if by_task
            else {}
        ),
        "updated": max((rating.date for rating in known.ratings.values()), default=None),
        "collection_available": has_collection,
        "counts": {
            "rated": status[STATUS_RATED],
            "sorted_out": status[STATUS_SORTED_OUT],
            "open": status[STATUS_OPEN],
            "owned": sum(1 for row in rows if row["owned"]),
            "owned_rated": sum(1 for r in rows if r["owned"] and r["status"] == STATUS_RATED),
        },
        "cards": rows,
    }


_BOARD_JSON_CACHE_MAX: Final = 4
_BOARD_JSON_GZIP_LEVEL: Final = 6
_board_cache_lock = threading.Lock()
_board_cache: OrderedDict[tuple[str, str, int], tuple[tuple[object, ...], bytes, bytes]] = (
    OrderedDict()
)
_board_build_locks: dict[tuple[str, str, int], threading.Lock] = {}


def _stat_file(path: Path) -> tuple[str, int, int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return (path.name, st.st_ino, st.st_mtime_ns, st.st_size)


def _sqlite_stamp(db_path: Path) -> tuple[object, ...]:
    stat = _stat_file(db_path)
    if stat is None:
        return ("missing",)
    try:
        with db_path.open("rb") as handle:
            header = handle.read(28)
        change_counter: bytes = header[24:28] if len(header) >= 28 else header
    except OSError:
        change_counter = b"unreadable"
    wal_path = db_path.with_name(f"{db_path.name}-wal")
    wal_stat = _stat_file(wal_path)
    wal_header = b""
    if wal_stat is not None:
        try:
            with wal_path.open("rb") as handle:
                wal_header = handle.read(32)
        except OSError:
            wal_header = b"unreadable"
    shm_stat = _stat_file(db_path.with_name(f"{db_path.name}-shm"))
    return (stat, change_counter, wal_stat, wal_header, shm_stat)


def _board_cache_stamp(deck: str, data_dir: Path, mutation_epoch: int) -> tuple[object, ...] | None:
    ratings_folder = ratings.DATA_DIR.resolve()
    manifest_stat = _stat_file(ratings_folder / ratings.MANIFEST)
    if manifest_stat is None:
        return None
    deck_dir = ratings_folder / deck
    try:
        rating_files = sorted(deck_dir.glob("*.jsonl"))
    except OSError:
        return None
    rating_stats: list[tuple[str, int, int, int]] = []
    for path in rating_files:
        info = _stat_file(path)
        if info is None:
            return None
        rating_stats.append(info)
    overlay_dir = data_dir / "finder_pool_2108"
    overlay_stamp: tuple[object, ...] | None = None
    if overlay_dir.is_dir():
        try:
            entries = sorted(overlay_dir.iterdir(), key=lambda p: p.name)
        except OSError:
            return None
        overlay_stamp = tuple(_stat_file(entry) for entry in entries)
    return (
        str(ratings_folder),
        manifest_stat,
        tuple(rating_stats),
        overlay_stamp,
        _sqlite_stamp(data_dir / DATABASE_NAME),
        mutation_epoch,
    )


def _encode_board(deck: str, players: int, data_dir: Path) -> tuple[bytes, bytes]:
    data = board(deck, players, data_dir)
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(
        "utf-8"
    )
    gz = gzip.compress(raw, compresslevel=_BOARD_JSON_GZIP_LEVEL)
    return raw, gz


def clear_board_json_cache() -> None:
    """Drop all cached serialized tier-list responses."""
    with _board_cache_lock:
        _board_cache.clear()


def board_json_bytes(
    deck: str,
    players: int = ratings.ANCHOR_PLAYERS,
    folder: str | Path | None = None,
    *,
    mutation_epoch: int = 0,
) -> tuple[bytes, bytes]:
    """Return cached ``(raw_json_bytes, gzip_json_bytes)`` for one commander board.

    Invalidates automatically whenever ratings files, the local pool overlay, SQLite's
    file change counter/WAL/SHM, or ``mutation_epoch`` changes. Errors are never cached.
    """
    if players not in ratings.PLAYERS:
        raise ValueError(f"players must be one of {ratings.PLAYERS}")
    if deck not in ratings.DECKS:
        raise ValueError(f"unsupported commander: {deck!r}")
    data_dir = Path(folder) if folder is not None else studio_data_dir()
    stamp = _board_cache_stamp(deck, data_dir, mutation_epoch)
    if stamp is None:
        return _encode_board(deck, players, data_dir)
    key = (str(data_dir.resolve()), deck, players)
    with _board_cache_lock:
        cached = _board_cache.get(key)
        if cached is not None and cached[0] == stamp:
            _board_cache.move_to_end(key)
            return cached[1], cached[2]
        build_lock = _board_build_locks.setdefault(key, threading.Lock())
    with build_lock:
        with _board_cache_lock:
            cached = _board_cache.get(key)
            if cached is not None and cached[0] == stamp:
                _board_cache.move_to_end(key)
                return cached[1], cached[2]
        raw, gz = _encode_board(deck, players, data_dir)
        with _board_cache_lock:
            _board_cache[key] = (stamp, raw, gz)
            _board_cache.move_to_end(key)
            while len(_board_cache) > _BOARD_JSON_CACHE_MAX:
                evicted, _ = _board_cache.popitem(last=False)
                if evicted != key and evicted not in _board_build_locks:
                    continue
                evicted_lock = _board_build_locks.get(evicted)
                if evicted_lock is not None and not evicted_lock.locked():
                    _board_build_locks.pop(evicted, None)
        return raw, gz


def attach_pool_ratings(
    payload: dict[str, object],
    commander_names: Sequence[str],
    *,
    players: int = ratings.ANCHOR_PLAYERS,
) -> dict[str, object]:
    """Add ``rating_*`` fields to a deck-builder pool of one of the two commanders."""
    if players not in ratings.PLAYERS:
        raise ValueError(f"unsupported table size (expected 4..8): {players!r}")
    deck = _DECK_OF.get(commander_names[0]) if len(commander_names) == 1 else None
    if deck is None:
        return payload
    known = ratings.load(deck)
    ranks = _role_ranks(known, players)
    by_task = bool(known.ratings) and all(bool(r.parts) for r in known.ratings.values())
    for group in ("cards", "unowned"):
        rows = payload.get(group)
        for card in rows if isinstance(rows, list) else []:
            if not isinstance(card, dict):
                continue
            oracle_id = str(card.get("oracle_id") or "")
            role_rank, role_total = ranks.get(oracle_id, (None, None))
            fields: Mapping[str, object] = rating_fields(
                known.ratings.get(oracle_id),
                oracle_id in known.sorted_out,
                players,
                role_rank=role_rank,
                role_total=role_total,
            )
            card.update({f"rating_{key}": value for key, value in fields.items()})
    payload["rating_deck"] = deck
    payload["rating_players"] = players
    if by_task:
        payload["rating_part_labels"] = {
            k: [{"en": en, "de": de} for en, de in v] for k, v in PART_LABELS.items()
        }
    return payload
