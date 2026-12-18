"""Public card data (Scryfall oracle file) in the Studio store, and what is derived from it.

The oracle file is public and carries nothing about the Owner. Card facts shown in the
Studio (color identity, legality, type, text, mana value) come from it once a collection
card is linked; the inventory workbook stays the source for what is owned.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import math
import sqlite3
from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path
from uuid import UUID

from .store import (
    COUNTED_SECTIONS,
    DataClass,
    StudioStore,
    now_utc,
    rebuild_corpus_deck_role,
    sha256_file,
)

_SKIPPED_LAYOUTS = frozenset(
    {"token", "double_faced_token", "emblem", "art_series", "planar", "scheme", "vanguard"}
)
_COLOR_ORDER = "WUBRG"
# Stored provenance for both complete and append-only Oracle imports.
SCRYFALL_ORACLE_SOURCE_URL = "https://scryfall.com/docs/api/bulk-data"


def _objects(path: Path) -> Iterator[dict[str, object]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip().rstrip(",")
            if len(line) < 3:
                continue
            value = json.loads(line)
            if isinstance(value, dict):
                yield value


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _letters(value: object) -> str:
    found = {str(item) for item in value} if isinstance(value, list) else set()
    return "".join(letter for letter in _COLOR_ORDER + "C" if letter in found)


def _faces(card: dict[str, object]) -> list[dict[str, object]]:
    faces = card.get("card_faces")
    if not isinstance(faces, list):
        return []
    return [face for face in faces if isinstance(face, dict)]


def _image(holder: dict[str, object]) -> str | None:
    uris = holder.get("image_uris")
    return _text(uris.get("normal")) if isinstance(uris, dict) else None


def _paper_availability(card: dict[str, object]) -> bool | None:
    games = card.get("games")
    if not isinstance(games, list) or not games or not all(isinstance(game, str) for game in games):
        return None
    return "paper" in games


def _write_paper_availability(
    db: sqlite3.Connection, source_id: str, availability: Iterable[tuple[str, bool]]
) -> None:
    db.executemany(
        "INSERT INTO scryfall_card_paper VALUES (?, ?, ?)",
        ((oracle_id, source_id, paper) for oracle_id, paper in availability),
    )


def _write_color_evidence(db: sqlite3.Connection, rows: Iterable[tuple[str, str, str]]) -> None:
    db.executemany("INSERT INTO scryfall_card_color_evidence VALUES (?, ?, ?)", rows)


def _row(
    card: dict[str, object], source_id: str, basis: str = "SCRYFALL_DEFAULT"
) -> tuple[object, ...] | None:
    oracle_id = _text(card.get("oracle_id"))
    name = _text(card.get("name"))
    layout = _text(card.get("layout")) or ""
    if oracle_id is None or name is None or layout in _SKIPPED_LAYOUTS:
        return None
    faces = _faces(card)
    text = _text(card.get("oracle_text"))
    if text is None and faces:
        if all(isinstance(face.get("oracle_text"), str) for face in faces):
            text = "\n//\n".join(str(face["oracle_text"]) for face in faces)
    elif card.get("oracle_text") == "":
        # A known blank (e.g. a vanilla card) differs from missing source text.
        text = ""
    cost = _text(card.get("mana_cost"))
    if cost is None and faces:
        cost = " // ".join(c for c in (str(f.get("mana_cost") or "") for f in faces) if c) or None
    front = _image(card) or (_image(faces[0]) if faces else None)
    back = _image(faces[1]) if len(faces) > 1 and _image(card) is None else None
    legalities = card.get("legalities")
    legality = str(legalities.get("commander")) if isinstance(legalities, dict) else "unknown"
    keywords = card.get("keywords")
    mana_value = card.get("cmc")
    rank = card.get("edhrec_rank")
    first = faces[0] if faces else card
    changer = card.get("game_changer")
    return (
        oracle_id,
        str(card.get("id")),
        name,
        name.split(" // ")[0],
        layout,
        cost,
        float(mana_value) if isinstance(mana_value, int | float) else None,
        _text(card.get("type_line")),
        text,
        _letters(card.get("color_identity")).replace("C", ""),
        legality,
        rank if isinstance(rank, int) else None,
        json.dumps(keywords if isinstance(keywords, list) else []),
        _letters(card.get("produced_mana")),
        _text(card.get("power")) or _text(first.get("power")),
        _text(card.get("toughness")) or _text(first.get("toughness")),
        int(changer) if isinstance(changer, bool) else None,
        _text(card.get("released_at")),
        front,
        back,
        source_id,
        _text(card.get("set")),
        _text(card.get("collector_number")),
        basis,
    )


_TOKEN_LAYOUTS = frozenset({"token", "double_faced_token"})


def _token_row(card: dict[str, object], source_id: str) -> tuple[object, ...] | None:
    layout = _text(card.get("layout")) or ""
    if layout not in _TOKEN_LAYOUTS:
        return None
    scryfall_id = _text(card.get("id"))
    name = _text(card.get("name"))
    if scryfall_id is None or name is None:
        return None
    faces = _faces(card)
    text = _text(card.get("oracle_text"))
    if text is None and faces:
        text = "\n//\n".join(str(face.get("oracle_text") or "") for face in faces)
    first = faces[0] if faces else card
    raw_colors = card.get("colors") if isinstance(card.get("colors"), list) else first.get("colors")
    colors = _letters(raw_colors).replace("C", "")
    front = _image(card) or (_image(faces[0]) if faces else None)
    return (
        scryfall_id,
        _text(card.get("oracle_id")),
        name,
        _text(card.get("type_line")) or _text(first.get("type_line")) or "",
        _text(card.get("power")) or _text(first.get("power")),
        _text(card.get("toughness")) or _text(first.get("toughness")),
        colors,
        text or "",
        front,
        source_id,
    )


def _card_token_parts(
    card: dict[str, object], oracle_id: str, source_id: str
) -> list[tuple[object, ...]]:
    parts = card.get("all_parts")
    if not isinstance(parts, list):
        return []
    out: list[tuple[object, ...]] = []
    for item in parts:
        if not isinstance(item, dict) or item.get("component") != "token":
            continue
        t_name = _text(item.get("name"))
        if t_name is None:
            continue
        t_id = _text(item.get("id")) or ""
        t_type = _text(item.get("type_line")) or ""
        t_uri = _text(item.get("uri"))
        out.append((oracle_id, t_id, t_name, t_type, t_uri, source_id))
    return out


def _is_standard(card: dict[str, object]) -> bool:
    """A plain standard printing (issue #1342): no full art, no borderless frame, no
    showcase or extended-art frame effect, and no promo marking of any kind."""
    if card.get("full_art"):
        return False
    if card.get("border_color") == "borderless":
        return False
    effects = card.get("frame_effects")
    if isinstance(effects, list) and {"showcase", "extendedart"} & {
        str(effect) for effect in effects
    }:
        return False
    if card.get("promo"):
        return False
    promo_types = card.get("promo_types")
    return not (isinstance(promo_types, list) and promo_types)


def _number_key(value: str) -> str:
    """Collector numbers compare without padding: ``067`` and ``67`` are one printing."""
    number = value.strip()
    return str(int(number)) if number.isdigit() else number.casefold()


def _owned_printings(store: StudioStore) -> dict[str, set[tuple[str, str, str | None]]]:
    """Owned printings by oracle name: ``(set, collector number, language)`` per name.

    Read from ``card_printing`` (the workbook's lot references, resolved to one primary
    printing per collection card). A database old enough to lack the table simply owns
    nothing, so no candidate can match exactly.
    """
    db = store.connection
    found = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'card_printing'"
    ).fetchone()
    if found is None:
        return {}
    owned: dict[str, set[tuple[str, str, str | None]]] = {}
    for row in db.execute(
        "SELECT c.oracle_name AS name, p.set_code, p.collector_number, p.lang "
        "FROM card_printing p JOIN card c USING (card_id)"
    ):
        if row["set_code"] is None or row["collector_number"] is None:
            continue
        owned.setdefault(str(row["name"]), set()).add(
            (
                str(row["set_code"]).casefold(),
                _number_key(str(row["collector_number"])),
                _text(row["lang"]),
            )
        )
    return owned


def _is_exact(
    card: dict[str, object], owned: Mapping[str, set[tuple[str, str, str | None]]]
) -> bool:
    """Whether this candidate is a printing the collection itself holds.

    The reference names the candidate by set and collector number; when it also names
    a language, the candidate must be printed in that language. A reference without a
    language matches any language.
    """
    name = _text(card.get("name"))
    refs = owned.get(name or "") or owned.get((name or "").split(" // ")[0])
    if not refs:
        return False
    key = (
        str(card.get("set") or "").casefold(),
        _number_key(str(card.get("collector_number") or "")),
    )
    lang = _text(card.get("lang"))
    return any(
        (ref_set, ref_number) == key
        and (ref_lang is None or (lang is not None and ref_lang.casefold() == lang.casefold()))
        for ref_set, ref_number, ref_lang in refs
    )


def _printing_rank(
    card: dict[str, object], row: tuple[object, ...], exact: bool, standard: bool
) -> tuple[int, int, int, int, int, int, int]:
    games = card.get("games")
    in_paper = int(isinstance(games, list) and "paper" in games)
    not_digital = int(not bool(card.get("digital")))
    english = int(card.get("lang") in {None, "en"})
    has_image = int(row[18] is not None)
    legal = int(row[10] == "legal" and row[4] != "reversible_card")
    return (int(exact), int(standard), in_paper, not_digital, english, has_image, legal)


def _source_files(path: Path) -> list[Path]:
    if path.is_dir():
        parts = sorted(path.glob("default-cards-*_part_*.jsonl"))
        if not parts:
            parts = sorted(
                p
                for p in path.iterdir()
                if p.is_file() and (p.name.endswith(".jsonl") or p.name.endswith(".jsonl.gz"))
            )
        if not parts:
            raise ValueError(f"{path}: no .jsonl or .jsonl.gz files found")
        return parts
    return [path]


def _source_digest(files: list[Path]) -> str:
    if len(files) == 1:
        return sha256_file(files[0])
    digest = hashlib.sha256()
    for item in files:
        digest.update(f"{item.name}:{sha256_file(item)}\n".encode("ascii"))
    return digest.hexdigest()


def _load_disambiguation(path: str | Path | None) -> dict[str, str]:
    if path is None:
        return {}
    file_path = Path(path)
    if not file_path.is_file():
        return {}
    with file_path.open(encoding="utf-8-sig", newline="") as handle:
        return {
            row["name"].strip(): row["selected_oracle_id"].strip()
            for row in csv.DictReader(handle)
            if row.get("name") and row.get("selected_oracle_id")
        }


def _date_from_name(name: str) -> str | None:
    import re

    m = re.search(r"(20\d{2})[-_]?(\d{2})[-_]?(\d{2})", name)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None


def _canonical_uuid(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


def _valid_append_identity(card: dict[str, object]) -> bool:
    # _row defaults missing color data to the empty (colorless) identity. An
    # incomplete subset is not evidence that a card is colorless or legal.
    colors = card.get("color_identity")
    legalities = card.get("legalities")
    return (
        isinstance(colors, list)
        and all(
            isinstance(color, str) and len(color) == 1 and color in _COLOR_ORDER for color in colors
        )
        and isinstance(legalities, dict)
        and legalities.get("commander") in ("legal", "not_legal", "banned", "restricted")
    )


def _reject_json_constant(_: str) -> object:
    raise ValueError("nonstandard JSON constant")


def _finite_json_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("nonfinite JSON number")
    return number


def _unique_json_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _valid_append_mana_value(card: dict[str, object]) -> bool:
    if "cmc" not in card:
        return True
    value = card["cmc"]
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    try:
        return value >= 0 and math.isfinite(value)
    except OverflowError:
        return False


def _valid_append_oracle_details(card: dict[str, object]) -> bool:
    # _row tolerates unnormalized data in the legacy snapshot importer.
    # An append may never replace a bad fact, so don't coerce it on this path.
    faces = card.get("card_faces")
    if faces is None:
        faces = []
    if not isinstance(faces, list):
        return False
    for part in (card, *faces):
        if not isinstance(part, dict):
            return False
        for field in ("oracle_text", "mana_cost"):
            value = part.get(field)
            if value is not None and not isinstance(value, str):
                return False
    keywords = card.get("keywords")
    return keywords is None or (
        isinstance(keywords, list) and all(isinstance(keyword, str) for keyword in keywords)
    )


def _append_oracle_rows(
    target: Path,
) -> tuple[str, dict[str, tuple[object, ...]], dict[str, bool]]:
    """Validate a normalized card-only file before writing anything to the store."""
    if not target.is_file() or not target.name.endswith((".jsonl", ".jsonl.gz")):
        raise ValueError("--append-missing requires a single .jsonl or .jsonl.gz file")
    raw = target.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    source_id = f"src:scryfall-oracle-subset:{digest}"
    buffer = io.BytesIO(raw)
    stream = gzip.GzipFile(fileobj=buffer) if target.suffix == ".gz" else buffer
    rows: dict[str, tuple[object, ...]] = {}
    paper: dict[str, bool] = {}
    printing_ids: set[str] = set()
    with io.TextIOWrapper(stream, encoding="utf-8") as lines:
        for index, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                card = json.loads(
                    line,
                    parse_constant=_reject_json_constant,
                    parse_float=_finite_json_float,
                    object_pairs_hook=_unique_json_fields,
                )
            except ValueError:
                raise ValueError(f"--append-missing: invalid JSON at line {index}") from None
            if (
                not isinstance(card, dict)
                or card.get("object") != "card"
                or not _canonical_uuid(card.get("oracle_id"))
                or not _canonical_uuid(card.get("id"))
                or not _text(card.get("name"))
                or not _text(card.get("layout"))
                or not _text(card.get("type_line"))
                or not _valid_append_identity(card)
                or not _valid_append_mana_value(card)
                or not _valid_append_oracle_details(card)
                or card.get("layout") in _SKIPPED_LAYOUTS
                or {"prices", "purchase_uris", "edhrec_rank"} & card.keys()
            ):
                raise ValueError(
                    f"--append-missing: expected a normalized Oracle card at line {index}"
                )
            row = _row(card, source_id)
            if row is None:
                raise ValueError(f"--append-missing: invalid Oracle card at line {index}")
            oracle_id = str(row[0])
            if oracle_id in rows:
                raise ValueError(f"--append-missing: repeated Oracle ID at line {index}")
            printing_id = str(row[1])
            if printing_id in printing_ids:
                raise ValueError(f"--append-missing: repeated Scryfall printing ID at line {index}")
            printing_ids.add(printing_id)
            rows[oracle_id] = row
            availability = _paper_availability(card)
            if availability is not None:
                paper[oracle_id] = availability
    if not rows:
        raise ValueError("--append-missing: no Oracle cards in the input")
    return digest, rows, paper


def _append_missing_scryfall_oracle(store: StudioStore, target: Path) -> dict[str, object]:
    digest, rows, paper = _append_oracle_rows(target)
    with store.connection as db:
        # Keep the identity reads and writes in the same writer transaction so
        # two appenders cannot both accept conflicting printings.
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        stored = list(db.execute("SELECT oracle_id, scryfall_id FROM scryfall_card"))
        existing = {str(row[0]) for row in stored}
        requested = {str(row[1]): oracle_id for oracle_id, row in rows.items()}
        for oracle_id, printing_id in stored:
            if printing_id in requested and requested[printing_id] != oracle_id:
                raise ValueError(
                    "--append-missing: Scryfall printing ID conflicts with the catalog"
                )
        missing = [row for oracle_id, row in rows.items() if oracle_id not in existing]
        new_printings = {str(row[1]): str(row[0]) for row in missing}
        if new_printings:
            for (printing_id,) in db.execute("SELECT scryfall_id FROM scryfall_token"):
                if printing_id in new_printings:
                    raise ValueError(
                        "--append-missing: Scryfall printing ID conflicts with a token"
                    )
            # Image resolution can join a collection printing to our new row by
            # this ID, even when it is not the catalog's preferred printing.
            for printing_id, oracle_id in db.execute(
                "SELECT p.scryfall_id, COALESCE(f.oracle_id, c.oracle_id) FROM card_printing p "
                "JOIN card c USING (card_id) LEFT JOIN card_fact f USING (card_id) "
                "WHERE p.scryfall_id IS NOT NULL"
            ):
                if printing_id in new_printings and new_printings[printing_id] != oracle_id:
                    raise ValueError(
                        "--append-missing: Scryfall printing ID conflicts with the collection"
                    )
        inserted = 0
        if missing:
            # Namespace subset sources separately from full-snapshot sources, even for
            # identical file bytes. A partial import must not advance catalog freshness.
            db.execute(
                "INSERT INTO source(source_id, data_class, title, sha256, snapshot_date, "
                "url, imported_at) VALUES (?, ?, ?, ?, NULL, ?, ?) "
                "ON CONFLICT(source_id) DO NOTHING",
                (
                    f"src:scryfall-oracle-subset:{digest}",
                    DataClass.ORIGINAL_SOURCE.value,
                    f"Scryfall Oracle subset: {target.name}",
                    digest,
                    SCRYFALL_ORACLE_SOURCE_URL,
                    now_utc(),
                ),
            )
            inserted = db.executemany(
                "INSERT INTO scryfall_card VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(oracle_id) DO NOTHING",
                missing,
            ).rowcount
            _write_paper_availability(
                db,
                f"src:scryfall-oracle-subset:{digest}",
                ((oid, available) for oid, available in paper.items() if oid not in existing),
            )
            # _append_oracle_rows strictly validated these original color lists.
            _write_color_evidence(db, ((str(row[0]), str(row[20]), str(row[9])) for row in missing))
    return {
        "mode": "append_missing",
        "complete_snapshot": False,
        "input_oracle_cards": len(rows),
        "inserted": inserted,
        "skipped_existing": len(rows) - inserted,
        "source_sha256": digest,
    }


def import_scryfall_oracle(
    store: StudioStore,
    path: str | Path,
    *,
    disambiguation_path: str | Path | None = None,
    append_missing: bool = False,
) -> dict[str, object]:
    """Replace the full Oracle snapshot and link the collection, unless append-only is explicit."""
    target = Path(path)
    if append_missing:
        if disambiguation_path is not None:
            raise ValueError("--append-missing cannot be combined with --disambiguation")
        return _append_missing_scryfall_oracle(store, target)
    files = _source_files(target)
    snapshot = _date_from_name(target.name) or _date_from_name(files[0].name)
    source_id = store.register_source(
        data_class=DataClass.ORIGINAL_SOURCE,
        title=target.name,
        sha256=_source_digest(files),
        snapshot_date=snapshot,
        url=SCRYFALL_ORACLE_SOURCE_URL,
    )
    owned = _owned_printings(store)
    by_oracle: dict[
        str, tuple[tuple[int, int, int, int, int, int, int], tuple[object, ...], bool, bool, bool]
    ] = {}
    candidates: dict[str, int] = {}
    paper: dict[str, bool | None] = {}
    token_rows: dict[str, tuple[object, ...]] = {}
    card_token_map: dict[tuple[str, str, str], tuple[object, ...]] = {}
    for file_path in files:
        for card in _objects(file_path):
            tok = _token_row(card, source_id)
            if tok is not None:
                token_rows[str(tok[0])] = tok
                continue
            exact = _is_exact(card, owned)
            row = _row(card, source_id, basis="EXACT_COLLECTION" if exact else "SCRYFALL_DEFAULT")
            if row is None:
                continue
            oracle_id = str(row[0])
            for tp in _card_token_parts(card, oracle_id, source_id):
                card_token_map[(str(tp[0]), str(tp[1]), str(tp[2]))] = tp
            candidates[oracle_id] = candidates.get(oracle_id, 0) + 1
            availability = _paper_availability(card)
            previous_availability = paper.get(oracle_id, False)
            # One known paper printing proves availability. A missing games list
            # otherwise prevents an all-digital conclusion for this identity.
            if availability is True or previous_availability is True:
                paper[oracle_id] = True
            elif availability is None or previous_availability is None:
                paper[oracle_id] = None
            else:
                paper[oracle_id] = False
            standard = _is_standard(card)
            rank = _printing_rank(card, row, exact, standard)
            previous = by_oracle.get(oracle_id)
            if previous is None or rank > previous[0]:
                by_oracle[oracle_id] = (rank, row, exact, standard, _valid_append_identity(card))
    rows: list[tuple[object, ...]] = []
    color_evidence: list[tuple[str, str, str]] = []
    basis_counts = {"EXACT_COLLECTION": 0, "STANDARD_RULE": 0, "SCRYFALL_DEFAULT": 0}
    for oracle_id, (_, row, exact, standard, color_verified) in by_oracle.items():
        basis = str(row[23])
        if not exact and standard and candidates[oracle_id] > 1:
            # the standard rule actually chose between several printings
            basis = "STANDARD_RULE"
            row = (*row[:23], basis)
        basis_counts[basis] += 1
        rows.append(row)
        if color_verified:
            color_evidence.append((oracle_id, source_id, str(row[9])))
    with store.connection as db:
        db.execute("DELETE FROM scryfall_card_color_evidence")
        db.execute("DELETE FROM scryfall_card_paper")
        db.execute("DELETE FROM scryfall_card")
        db.executemany(
            "INSERT OR REPLACE INTO scryfall_card VALUES "
            "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        _write_paper_availability(
            db,
            source_id,
            ((oid, available) for oid, available in paper.items() if available is not None),
        )
        _write_color_evidence(db, color_evidence)
        has_token_tables = db.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' "
            "AND name IN ('scryfall_token', 'scryfall_card_token')"
        ).fetchone()[0]
        if int(has_token_tables) == 2:
            db.execute("DELETE FROM scryfall_token")
            db.execute("DELETE FROM scryfall_card_token")
            if token_rows:
                db.executemany(
                    "INSERT OR REPLACE INTO scryfall_token VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    list(token_rows.values()),
                )
            if card_token_map:
                db.executemany(
                    "INSERT OR REPLACE INTO scryfall_card_token VALUES (?, ?, ?, ?, ?, ?)",
                    list(card_token_map.values()),
                )
    report: dict[str, object] = {
        "oracle_cards": len(rows),
        "tokens": len(token_rows),
        "card_token_links": len(card_token_map),
        "files": len(files),
        "printings_exact": basis_counts["EXACT_COLLECTION"],
        "printings_standard": basis_counts["STANDARD_RULE"],
        "printings_default": basis_counts["SCRYFALL_DEFAULT"],
    }
    report.update(link_collection(store, disambiguation=_load_disambiguation(disambiguation_path)))
    report.update(relink_corpus(store))
    return report


def link_collection(
    store: StudioStore, *, disambiguation: Mapping[str, str] | None = None
) -> dict[str, object]:
    """Give every collection card its oracle id by exact name (full name or front face).

    A name that fits no card or more than one stays unlinked and keeps its workbook facts,
    unless paper-legal non-reversible priority or explicit disambiguation selects a single card.
    """
    db = store.connection
    linked = 0
    unlinked: list[str] = []
    preferred = disambiguation or {}
    with db:
        for card in db.execute("SELECT card_id, oracle_name FROM card").fetchall():
            name = str(card["oracle_name"])
            chosen: str | None = None
            if name in preferred:
                explicit = db.execute(
                    "SELECT oracle_id FROM scryfall_card WHERE oracle_id = ?", (preferred[name],)
                ).fetchone()
                if explicit is not None:
                    chosen = str(explicit["oracle_id"])
            if chosen is None:
                found = (
                    db.execute(
                        "SELECT oracle_id, layout, commander_legality FROM scryfall_card "
                        "WHERE name = ?",
                        (name,),
                    ).fetchall()
                    or db.execute(
                        "SELECT oracle_id, layout, commander_legality FROM scryfall_card "
                        "WHERE front_name = ?",
                        (name,),
                    ).fetchall()
                )
                if len(found) > 1:
                    narrowed = [
                        row
                        for row in found
                        if row["layout"] != "reversible_card"
                        and row["commander_legality"] == "legal"
                    ]
                    if len(narrowed) == 1:
                        found = narrowed
                if len(found) == 1:
                    chosen = str(found[0]["oracle_id"])
            if chosen is not None:
                db.execute(
                    "UPDATE card SET oracle_id = ? WHERE card_id = ?",
                    (chosen, card["card_id"]),
                )
                linked += 1
            else:
                unlinked.append(name)
    return {
        "linked": linked,
        "unlinked": sorted(unlinked),
        "fact_differences": fact_differences(store),
    }


def fact_differences(store: StudioStore) -> list[dict[str, str]]:
    """Collection cards whose workbook facts differ from the public card data."""
    found: list[dict[str, str]] = []
    for row in store.connection.execute(
        "SELECT c.oracle_name, c.color_identity AS own_colors, c.commander_legal AS own_legal, "
        "s.color_identity, s.commander_legality FROM card c "
        "JOIN scryfall_card s USING (oracle_id) ORDER BY c.oracle_name"
    ):
        name = str(row["oracle_name"])
        own = "".join(x for x in _COLOR_ORDER if x in str(row["own_colors"] or ""))
        if own != row["color_identity"]:
            found.append(
                {
                    "oracle_name": name,
                    "field": "color_identity",
                    "workbook": own,
                    "public": str(row["color_identity"]),
                }
            )
        if row["own_legal"] is not None and bool(row["own_legal"]) != (
            row["commander_legality"] == "legal"
        ):
            found.append(
                {
                    "oracle_name": name,
                    "field": "commander_legal",
                    "workbook": str(row["own_legal"]),
                    "public": str(row["commander_legality"]),
                }
            )
    return found


def name_resolver(store: StudioStore) -> dict[str, str]:
    """Card name -> oracle id for every name that fits exactly one public card.

    A name is the full card name or the front face; a full-name match wins over a front-face
    match. When several cards share a name, paper-legal non-reversible printings narrow the
    choice (the same rule as ``link_collection``); a name that stays ambiguous is left out
    and so stays unresolved. Collection cards keep the oracle id they were linked to."""
    db = store.connection
    found: dict[str, set[str]] = {}
    front_found: dict[str, set[str]] = {}
    legal: set[str] = set()
    for row in db.execute(
        "SELECT oracle_id, name, front_name, layout, commander_legality FROM scryfall_card"
    ):
        oracle_id = str(row["oracle_id"])
        found.setdefault(str(row["name"]), set()).add(oracle_id)
        front_found.setdefault(str(row["front_name"]), set()).add(oracle_id)
        if row["layout"] != "reversible_card" and row["commander_legality"] == "legal":
            legal.add(oracle_id)
    names: dict[str, str] = {}
    for table in (front_found, found):  # the full name overrides a front face of another card
        for name, ids in table.items():
            chosen = ids if len(ids) == 1 else ids & legal
            if len(chosen) == 1:
                names[name] = next(iter(chosen))
            elif name in names and table is found:
                del names[name]
    for row in db.execute("SELECT oracle_name, oracle_id FROM card WHERE oracle_id IS NOT NULL"):
        names[str(row["oracle_name"])] = str(row["oracle_id"])
    return names


def corpus_content_fingerprint(rows: Iterable[tuple[str, str, int]]) -> str:
    """Content fingerprint of a deck: a hash over its (key, section, quantity) rows.

    The one framing every corpus fingerprint uses; the deck list importer hashes it
    over source card names, :func:`refresh_corpus_fingerprints` over oracle keys."""
    digest = hashlib.sha256()
    for key, section, quantity in sorted(rows):
        digest.update(f"{key}\x00{section}\x00{quantity}\n".encode())
    return digest.hexdigest()


def refresh_corpus_fingerprints(db: sqlite3.Connection) -> dict[str, int]:
    """Re-derive the content fingerprint of every deck list deck from its oracle ids.

    The deck list importer fingerprints the source spellings of card names, so one
    physical deck listed by two sources under two spellings of one card (EDHREC's
    front face against Archidekt's full ``Front // Back`` name) carries two
    fingerprints and counts twice wherever a universe collapses decks by fingerprint.
    Once the deck's names are linked to oracle ids, this step re-derives the
    fingerprint over oracle keys: a linked row keys on its oracle id, an unlinked row
    keeps its source name as its key. An unlinked name can therefore only keep two
    spellings of one deck apart, never merge two decks — a name the resolver would
    not decide decides nothing here either.

    Only decks whose card rows all carry the deck list importer's ``source_name``
    status are re-derived; decks another import step wrote (a register or hub file)
    keep the fingerprint their file supplied. ``duplicate_of`` of the re-derived
    decks is re-derived with them, by the lowest deck id of each fingerprint group
    (the rule the importer's stale-mark release applies); the mark stays
    informational — universe counts read the fingerprint, not the mark. The step is
    a pure function of the stored rows, so it runs after every linking step and a
    later link simply re-derives again. Returns what changed."""
    rows_by_deck: dict[str, list[tuple[str, str, str | None, int]]] = {}
    statuses: dict[str, set[str]] = {}
    for deck_id, name, section, oracle_id, quantity, status in db.execute(
        "SELECT deck_id, card_name, section, oracle_id, quantity, normalization_status "
        "FROM corpus_deck_card"
    ):
        rows_by_deck.setdefault(str(deck_id), []).append(
            (str(name), str(section), oracle_id, int(quantity))
        )
        statuses.setdefault(str(deck_id), set()).add(str(status))
    stored = {
        str(row[0]): (str(row[1]), row[2])
        for row in db.execute("SELECT deck_id, fingerprint, duplicate_of FROM corpus_deck")
    }
    groups: dict[str, list[str]] = {}
    new_fingerprint: dict[str, str] = {}
    for deck_id, rows in rows_by_deck.items():
        if deck_id not in stored or statuses[deck_id] != {"source_name"}:
            continue
        merged: dict[tuple[str, str], int] = {}
        for name, section, oracle_id, quantity in rows:
            if quantity <= 0:
                continue
            key = f"oid:{oracle_id}" if oracle_id is not None else f"name:{name}"
            merged[(key, section)] = merged.get((key, section), 0) + quantity
        fingerprint = corpus_content_fingerprint(
            [(key, section, quantity) for (key, section), quantity in merged.items()]
        )
        new_fingerprint[deck_id] = fingerprint
        groups.setdefault(fingerprint, []).append(deck_id)
    rederived = 0
    for deck_id, fingerprint in new_fingerprint.items():
        if stored[deck_id][0] != fingerprint:
            db.execute(
                "UPDATE corpus_deck SET fingerprint = ? WHERE deck_id = ?",
                (fingerprint, deck_id),
            )
            rederived += 1
    collapsed = 0
    marks = 0
    for _fingerprint, deck_ids in groups.items():
        if len(deck_ids) > 1 and len({stored[deck_id][0] for deck_id in deck_ids}) > 1:
            collapsed += 1
        canonical = min(deck_ids)
        for deck_id in deck_ids:
            mark = None if deck_id == canonical else canonical
            if stored[deck_id][1] != mark:
                db.execute(
                    "UPDATE corpus_deck SET duplicate_of = ? WHERE deck_id = ?",
                    (mark, deck_id),
                )
                marks += 1
    return {
        "corpus_fingerprints_rederived": rederived,
        "corpus_fingerprint_groups_collapsed": collapsed,
        "corpus_duplicate_marks_rederived": marks,
    }


def relink_corpus(store: StudioStore) -> dict[str, object]:
    """Give every source-deck card without an oracle id its oracle id by name, then rebuild
    what is derived from it (deck fingerprints, deck statistics, roles per deck).

    The step does not depend on the order of the imports: it runs at the end of the card data
    import and of the deck list import, and nothing changes when it has nothing to link.
    A name that matches no card or several cards stays NULL and is returned in
    ``unresolved_names`` with the number of card rows it stands for."""
    db = store.connection
    if store.count("scryfall_card") == 0:
        waiting = int(
            db.execute("SELECT COUNT(*) FROM corpus_deck_card WHERE oracle_id IS NULL").fetchone()[
                0
            ]
        )
        return {
            "corpus_cards_linked": 0,
            "corpus_cards_unresolved": waiting,
            "corpus_unresolved_names": [],
            "corpus_relink_status": "NO_CARD_DATA",
            "corpus_decks_with_stats": store.count("corpus_deck_stat"),
        }
    names = name_resolver(store)
    with db:
        pending = db.execute(
            "SELECT DISTINCT card_name FROM corpus_deck_card WHERE oracle_id IS NULL"
        ).fetchall()
        linked = 0
        for row in pending:
            oracle_id = names.get(str(row["card_name"]))
            if oracle_id is not None:
                cursor = db.execute(
                    "UPDATE corpus_deck_card SET oracle_id = ? "
                    "WHERE card_name = ? AND oracle_id IS NULL",
                    (oracle_id, row["card_name"]),
                )
                linked += cursor.rowcount
        unresolved = [
            (str(row[0]), int(row[1]))
            for row in db.execute(
                "SELECT card_name, COUNT(*) FROM corpus_deck_card WHERE oracle_id IS NULL "
                "GROUP BY card_name ORDER BY card_name"
            )
        ]
        fingerprints = refresh_corpus_fingerprints(db)
        refresh_corpus_stats(store)
        if store.count("card_role"):
            rebuild_corpus_deck_role(db)
    return {
        **fingerprints,
        "corpus_cards_linked": linked,
        "corpus_cards_unresolved": sum(count for _, count in unresolved),
        "corpus_unresolved_names": [name for name, _ in unresolved],
        "corpus_relink_status": "OK",
        "corpus_decks_with_stats": store.count("corpus_deck_stat"),
    }


def refresh_corpus_stats(store: StudioStore) -> dict[str, object]:
    """Per source deck: lands, creatures and mana value, counted from the public card data.

    A land is a card whose front type line says Land. Cards that are not found in the
    card data are not counted; ``resolved`` says how many cards of the deck were found.
    """
    placeholders = ", ".join("?" for _ in COUNTED_SECTIONS)
    with store.connection as db:
        db.execute("DELETE FROM corpus_deck_stat")
        db.execute(
            "INSERT INTO corpus_deck_stat "
            "SELECT k.deck_id, SUM(k.quantity), "
            "SUM(CASE WHEN s.oracle_id IS NULL THEN 0 ELSE k.quantity END), "
            "SUM(CASE WHEN s.front_type LIKE '%Land%' THEN k.quantity ELSE 0 END), "
            "SUM(CASE WHEN s.front_type LIKE '%Creature%' THEN k.quantity ELSE 0 END), "
            "SUM(CASE WHEN s.oracle_id IS NOT NULL AND s.front_type NOT LIKE '%Land%' "
            "THEN k.quantity * COALESCE(s.mana_value, 0) ELSE 0 END), "
            "SUM(CASE WHEN s.oracle_id IS NOT NULL AND s.front_type NOT LIKE '%Land%' "
            "THEN k.quantity ELSE 0 END) "
            "FROM corpus_deck_card k LEFT JOIN ("
            "  SELECT oracle_id, mana_value, CASE WHEN INSTR(type_line, ' // ') > 0 "
            "  THEN SUBSTR(type_line, 1, INSTR(type_line, ' // ') - 1) ELSE type_line END "
            "  AS front_type FROM scryfall_card) s ON s.oracle_id = k.oracle_id "
            f"WHERE k.section IN ({placeholders}) GROUP BY k.deck_id",
            tuple(COUNTED_SECTIONS),
        )
    return {"corpus_decks_with_stats": store.count("corpus_deck_stat")}


def import_cohort(store: StudioStore, path: str | Path, *, cohort: str) -> dict[str, object]:
    """Name a group of source decks: every ``deck_id`` in the CSV file joins ``cohort``."""
    file_path = Path(path)
    store.register_source(
        data_class=DataClass.NORMALIZED_SOURCE,
        title=file_path.name,
        sha256=sha256_file(file_path),
    )
    with file_path.open(encoding="utf-8-sig", newline="") as handle:
        wanted = {row["deck_id"] for row in csv.DictReader(handle) if row.get("deck_id")}
    known = {str(row[0]) for row in store.connection.execute("SELECT deck_id FROM corpus_deck")}
    with store.connection as db:
        db.execute("DELETE FROM corpus_cohort WHERE cohort = ?", (cohort,))
        db.executemany(
            "INSERT INTO corpus_cohort(cohort, deck_id) VALUES (?, ?)",
            [(cohort, deck_id) for deck_id in sorted(wanted & known)],
        )
    return {"cohort": cohort, "decks": len(wanted & known), "unknown_decks": len(wanted - known)}
