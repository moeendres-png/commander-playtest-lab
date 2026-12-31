"""Deck revisions: immutable 100-card snapshots with a content hash, and their data checks.

The checks here are construction checks on data (count, singleton, color identity, ownership).
They do not adjudicate Magic rules; the pinned Rules Core's deck import stays the binding
readiness check before a game.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Final, Literal

from .store import StudioStore, ensure_scryfall_cards, now_utc

DECK_SIZE = 100
_COLORS = frozenset("WUBRG")


@dataclass(frozen=True)
class RevisionCard:
    card_id: str
    quantity: int = 1
    zone: str = "main"


@dataclass(frozen=True)
class DeckIssue:
    """One finding of the data check. ``severity`` is ``error`` or ``warning``."""

    code: str
    severity: str
    message: str
    card_id: str | None = None


def color_set(color_identity: str | None) -> frozenset[str]:
    return frozenset(letter for letter in (color_identity or "") if letter in _COLORS)


def deck_hash(cards: Iterable[RevisionCard]) -> str:
    """Content hash of a revision: independent of input order, sensitive to every card."""
    canonical = sorted((card.zone, card.card_id, card.quantity) for card in cards)
    payload = json.dumps(canonical, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def _merge(cards: Iterable[RevisionCard]) -> list[RevisionCard]:
    merged: dict[tuple[str, str], int] = {}
    for card in cards:
        if card.quantity <= 0:
            raise ValueError(f"quantity must be positive: {card.card_id}")
        if card.zone not in {"main", "commander"}:
            raise ValueError(f"unknown zone: {card.zone}")
        merged[(card.zone, card.card_id)] = merged.get((card.zone, card.card_id), 0) + card.quantity
    return [RevisionCard(card_id, qty, zone) for (zone, card_id), qty in sorted(merged.items())]


class _Unchecked(Enum):
    UNCHECKED = "unchecked"


UNCHECKED: Final = _Unchecked.UNCHECKED
"""``expected_parent`` not given: the branch moves without a check (old clients, Owner imports)."""

ExpectedParent = str | Literal[_Unchecked.UNCHECKED] | None

ExpectedDraft = str | Literal[_Unchecked.UNCHECKED] | None
"""The draft stamp the writer last saw for the branch (#2312): a stamp, ``None`` for
"this writer held no draft", or ``UNCHECKED`` when the field was left out (old clients).
Left out never deletes a draft: an unobserved draft is preserved and reported."""

DraftStatus = Literal["dropped", "preserved", "none"]
"""What a save did with the branch draft: deleted the exactly named one, kept a draft it
must not delete, or found no draft to delete."""

STALE_PARENT_MESSAGE = (
    "Zweig hat sich geändert; Entwurf ist veraltet. Lade den aktuellen Stand, "
    "um nichts zu überschreiben."
)
NEW_BRANCH_EXISTS_MESSAGE = (
    "Zweig hat sich geändert; Entwurf ist veraltet: der Zweig existiert bereits. "
    "Wähle einen anderen Namen oder lade den aktuellen Stand."
)
STALE_DRAFT_MESSAGE = (
    "Entwurf wurde in einem anderen Tab geändert; nichts gespeichert. "
    "Lade den aktuellen Stand, um nichts zu überschreiben."
)


class StaleParent(Exception):
    """The branch head is not the one the writer expected (#1727); nothing was written.

    Deliberately not a ``ValueError``: routes answer it with 409, not 422."""


class StaleDraft(Exception):
    """The branch draft is not the one the writer expected (#2312); nothing was written.

    Deliberately not a ``ValueError``: routes answer it with 409, not 422."""


def branch_head(db: sqlite3.Connection, deck_id: str, branch: str) -> str | None:
    """The revision ``branch`` of ``deck_id`` points to, or ``None`` when there is no branch."""
    row = db.execute(
        "SELECT revision_id FROM deck_branch WHERE deck_id = ? AND branch = ?",
        (deck_id, branch),
    ).fetchone()
    return None if row is None else str(row[0])


def _revision_exists(db: sqlite3.Connection, revision_id: str) -> bool:
    row = db.execute("SELECT 1 FROM deck_revision WHERE revision_id = ?", (revision_id,))
    return row.fetchone() is not None


def _draft_row(db: sqlite3.Connection, deck_id: str, branch: str) -> tuple[str | None, str] | None:
    """``(base_revision_id, updated_at)`` of the branch draft, or ``None`` when there is none."""
    row = db.execute(
        "SELECT base_revision_id, updated_at FROM deck_draft WHERE deck_id = ? AND branch = ?",
        (deck_id, branch),
    ).fetchone()
    if row is None:
        return None
    return (None if row[0] is None else str(row[0]), str(row[1]))


def _delete_named_draft(db: sqlite3.Connection, deck_id: str, branch: str, stamp: str) -> None:
    """Delete the draft only while it still carries ``stamp`` (inside the write transaction)."""
    db.execute(
        "DELETE FROM deck_draft WHERE deck_id = ? AND branch = ? AND updated_at = ?",
        (deck_id, branch, stamp),
    )


def create_revision(
    store: StudioStore,
    *,
    deck_id: str,
    name: str,
    cards: Iterable[RevisionCard],
    parent_revision_id: str | None = None,
    note: str = "",
    source_id: str | None = None,
    branch: str = "main",
    expected_parent: ExpectedParent = UNCHECKED,
) -> str:
    """Store a revision and move ``branch`` to it, without touching any draft.

    The contract of ``create_revision_with_draft`` with the draft left unchecked: internal
    callers (imports, module compile) never delete a draft through this path (#2312).
    """
    revision_id, _status = create_revision_with_draft(
        store,
        deck_id=deck_id,
        name=name,
        cards=cards,
        parent_revision_id=parent_revision_id,
        note=note,
        source_id=source_id,
        branch=branch,
        expected_parent=expected_parent,
    )
    return revision_id


def create_revision_with_draft(
    store: StudioStore,
    *,
    deck_id: str,
    name: str,
    cards: Iterable[RevisionCard],
    parent_revision_id: str | None = None,
    note: str = "",
    source_id: str | None = None,
    branch: str = "main",
    expected_parent: ExpectedParent = UNCHECKED,
    expected_draft_updated_at: ExpectedDraft = UNCHECKED,
) -> tuple[str, DraftStatus]:
    """Store a new immutable revision, move ``branch`` to it, settle its draft atomically.

    Returns ``(revision_id, draft_status)``. The same content under the same deck gives the
    same id, so storing it twice changes nothing. An incomplete or illegal list may be
    stored: a deck under construction is a revision too. ``validate_revision`` says what is
    wrong with it.

    ``expected_parent`` (optimistic concurrency, #1727): the head the writer last saw for
    ``branch``; ``None`` means the writer creates a new branch. When the current head differs,
    ``StaleParent`` is raised and neither the revision, the deck nor the branch pointer is
    written. Left out, the branch moves unchecked. When the head already is this revision,
    the save succeeds without writing (idempotent). An unknown ``parent_revision_id`` is a
    ``ValueError`` and writes nothing.

    ``expected_draft_updated_at`` (#2312): the stamp of the branch draft the writer last
    saw; ``None`` means the writer held no draft. On a save that moves the branch, a draft
    that is not exactly that one (a newer stamp, an unexpected draft for ``None``, or a
    draft based on another revision than the expected head) raises ``StaleDraft`` and
    nothing is written; the exactly named draft is deleted in the same transaction. A named
    draft that is already gone deletes nothing (``"none"``). Left out (old clients), the
    draft is never deleted: it is preserved and reported as ``"preserved"``. On an
    idempotent save (the head already is this revision, e.g. a retry after a lost answer)
    only the exactly named draft on the expected or current base is deleted; any other
    draft is preserved and reported, never silently dropped. The head check, the draft
    check, the revision writes and the draft deletion share one write transaction
    (``BEGIN IMMEDIATE``), so no other writer can move the branch or replace the draft
    in between.
    """
    merged = _merge(cards)
    digest = deck_hash(merged)
    revision_id = f"{deck_id}@{digest[:16]}"
    db = store.connection
    # commits catalog rows on its own (``with db``): it must run before the write lock below
    ensure_scryfall_cards(store, (card.card_id for card in merged))
    known = {str(row[0]) for row in db.execute("SELECT card_id FROM card")}
    missing = sorted({card.card_id for card in merged} - known)
    if missing:
        raise ValueError(f"unknown card ids: {missing[:5]}")
    if parent_revision_id is None and isinstance(expected_parent, str):
        parent_revision_id = expected_parent
    if db.in_transaction:
        # the former ``with db`` committed whatever the caller left open; keep that, then take
        # the write lock for the check and the writes alone
        db.commit()
    db.execute("BEGIN IMMEDIATE")
    try:
        head = branch_head(db, deck_id, branch)
        if expected_parent is not UNCHECKED and head != expected_parent and head != revision_id:
            raise StaleParent(
                NEW_BRANCH_EXISTS_MESSAGE if expected_parent is None else STALE_PARENT_MESSAGE
            )
        draft = _draft_row(db, deck_id, branch)
        if head == revision_id:
            # The branch already holds exactly the state the writer wants (the same save
            # sent again, a double click, a retry after a lost answer): succeed without
            # moving anything. The revision's stored parent belongs to its first writer,
            # not to the branch, so it is not compared. Only the exactly named draft on
            # the expected or current base goes; a newer or unobserved draft is preserved
            # and reported, never deleted by the retry (#2312).
            allowed_bases: set[str | None] = {head}
            if expected_parent is not UNCHECKED:
                allowed_bases.add(expected_parent)
            if draft is None:
                status: DraftStatus = "none"
            elif (
                isinstance(expected_draft_updated_at, str)
                and draft[1] == expected_draft_updated_at
                and draft[0] in allowed_bases
            ):
                _delete_named_draft(db, deck_id, branch, expected_draft_updated_at)
                status = "dropped"
            else:
                status = "preserved"
            db.commit()
            return revision_id, status
        # A save that moves the branch is bound to the exact draft the writer observed.
        expected_base = head if expected_parent is UNCHECKED else expected_parent
        if expected_draft_updated_at is UNCHECKED:
            # old client: the draft was never observed, so it is never deleted here
            status = "preserved" if draft is not None else "none"
        elif expected_draft_updated_at is None:
            if draft is not None:
                raise StaleDraft(STALE_DRAFT_MESSAGE)
            status = "none"
        elif draft is None:
            status = "none"
        elif draft[1] != expected_draft_updated_at or draft[0] != expected_base:
            raise StaleDraft(STALE_DRAFT_MESSAGE)
        else:
            status = "dropped"
        db.execute(
            "INSERT OR IGNORE INTO deck(deck_id, name, created_at) VALUES (?, ?, ?)",
            (deck_id, name, now_utc()),
        )
        exists = db.execute(
            "SELECT 1 FROM deck_revision WHERE revision_id = ?", (revision_id,)
        ).fetchone()
        if exists is None:
            if parent_revision_id is not None and not _revision_exists(db, parent_revision_id):
                raise ValueError(f"unknown parent revision: {parent_revision_id}")
            db.execute(
                "INSERT INTO deck_revision(revision_id, deck_id, parent_revision_id, deck_hash, "
                "note, source_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (revision_id, deck_id, parent_revision_id, digest, note, source_id, now_utc()),
            )
            db.executemany(
                "INSERT INTO deck_revision_card(revision_id, card_id, zone, quantity) "
                "VALUES (?, ?, ?, ?)",
                [(revision_id, card.card_id, card.zone, card.quantity) for card in merged],
            )
        db.execute(
            "INSERT INTO deck_branch(deck_id, branch, revision_id) VALUES (?, ?, ?) "
            "ON CONFLICT(deck_id, branch) DO UPDATE SET revision_id = excluded.revision_id",
            (deck_id, branch, revision_id),
        )
        if status == "dropped" and isinstance(expected_draft_updated_at, str):
            # same transaction as the branch move: a failing delete rolls the save back
            _delete_named_draft(db, deck_id, branch, expected_draft_updated_at)
        # inside the ``try``: a failing COMMIT (a reader holds the lock past the busy timeout)
        # is rolled back, so no later ``with db`` on this connection commits these writes
        db.commit()
    except BaseException:
        db.rollback()
        raise
    return revision_id, status


_ROW_COLUMNS = (
    "rc.card_id, rc.zone, rc.quantity, c.oracle_name, c.engine_name, "
    "c.color_identity, c.is_basic_land, c.commander_legal, c.type_line, c.oracle_text, "
    "c.mana_cost, c.mana_value, c.produced_mana, c.layout, "
    "i.available_lower_bound, i.reserved "
)


def revision_rows(store: StudioStore, revision_id: str) -> list[sqlite3.Row]:
    rows = store.connection.execute(
        f"SELECT {_ROW_COLUMNS} FROM deck_revision_card rc JOIN card_fact c USING (card_id) "
        "LEFT JOIN inventory i USING (card_id) WHERE rc.revision_id = ? "
        "ORDER BY rc.zone, c.oracle_name",
        (revision_id,),
    ).fetchall()
    if not rows:
        raise KeyError(revision_id)
    return rows


EXPORT_TEXT_FORMATS = ("plain", "moxfield")


def export_text(rows: Iterable[sqlite3.Row], text_format: str) -> str:
    """The list as text with the commander zone marked, names exactly as the store holds them.

    ``plain``: ``n Name`` per line, the commander first. ``moxfield``: the block
    ``Commander`` / ``Deck`` that the list import reads (also Moxfield and Archidekt text
    imports). Order is fixed: commander zone first, then name; equal names are summed.
    Raises ``ValueError`` for an unknown format.
    """
    if text_format not in EXPORT_TEXT_FORMATS:
        raise ValueError(text_format)
    zones: dict[str, dict[str, int]] = {"commander": {}, "main": {}}
    for row in rows:
        zone = zones["commander" if row["zone"] == "commander" else "main"]
        name = str(row["oracle_name"])
        zone[name] = zone.get(name, 0) + int(row["quantity"])
    commander = [f"{qty} {name}" for name, qty in sorted(zones["commander"].items())]
    deck = [f"{qty} {name}" for name, qty in sorted(zones["main"].items())]
    if text_format == "plain":
        return "\n".join([*commander, *deck]) + "\n"
    return "\n".join(["Commander", *commander, "", "Deck", *deck]) + "\n"


def list_rows(store: StudioStore, cards: Iterable[RevisionCard]) -> list[sqlite3.Row]:
    """The same rows as ``revision_rows`` for a list that is not stored as a revision."""
    db = store.connection
    # The work list is a connection-private TEMP table. Filling it opens a transaction; when
    # none was open before, it is closed right away (it holds only this temp table), so the
    # per-store-state cache (``cache.cached``, which stands aside during an open transaction)
    # keeps serving later reads of the same request.
    was_open = db.in_transaction
    db.execute(
        "CREATE TEMP TABLE IF NOT EXISTS work_list "
        "(card_id TEXT NOT NULL, zone TEXT NOT NULL, quantity INTEGER NOT NULL)"
    )
    db.execute("DELETE FROM work_list")
    db.executemany(
        "INSERT INTO work_list(card_id, zone, quantity) VALUES (?, ?, ?)",
        [(card.card_id, card.zone, card.quantity) for card in _merge(cards)],
    )
    if not was_open:
        db.commit()
    return db.execute(
        "SELECT "
        "rc.card_id, rc.zone, rc.quantity, "
        "COALESCE(c.oracle_name, s.name) AS oracle_name, "
        "COALESCE(c.engine_name, CASE WHEN s.layout = 'split' THEN s.name ELSE COALESCE(s.front_name, s.name) END) AS engine_name, "
        "COALESCE(c.color_identity, s.color_identity) AS color_identity, "
        "COALESCE(c.is_basic_land, CASE WHEN s.type_line LIKE 'Basic %Land%' THEN 1 ELSE 0 END) AS is_basic_land, "
        "COALESCE(c.commander_legal, CASE WHEN s.commander_legality IS NULL THEN NULL WHEN s.commander_legality = 'legal' THEN 1 ELSE 0 END) AS commander_legal, "
        "COALESCE(c.type_line, s.type_line) AS type_line, "
        "COALESCE(c.oracle_text, s.oracle_text) AS oracle_text, "
        "COALESCE(c.mana_cost, s.mana_cost) AS mana_cost, "
        "COALESCE(c.mana_value, s.mana_value) AS mana_value, "
        "COALESCE(c.produced_mana, s.produced_mana) AS produced_mana, "
        "COALESCE(c.layout, s.layout) AS layout, "
        "i.available_lower_bound, i.reserved "
        "FROM work_list rc "
        "LEFT JOIN card_fact c USING (card_id) "
        "LEFT JOIN scryfall_card s ON c.card_id IS NULL "
        # written so that the key of scryfall_card is used: the joined text would read every card
        "AND substr(rc.card_id, 1, 9) = 'scryfall:' AND s.oracle_id = substr(rc.card_id, 10) "
        "LEFT JOIN inventory i USING (card_id) "
        "WHERE c.card_id IS NOT NULL OR s.oracle_id IS NOT NULL "
        "ORDER BY rc.zone, COALESCE(c.oracle_name, s.name)"
    ).fetchall()


_COPY_WORDS = {
    word: number
    for number, word in enumerate(
        ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"), start=2
    )
}


def copy_limit(is_basic_land: object, oracle_text: object) -> int | None:
    """Copies one deck may hold by the card's own text; ``None`` is any number."""
    text = str(oracle_text or "")
    if is_basic_land or "A deck can have any number of cards named" in text:
        return None
    up_to = re.search(r"A deck can have up to (\w+) cards named", text)
    return 1 if up_to is None else _COPY_WORDS.get(up_to.group(1), 1)


def validate_revision(
    store: StudioStore, revision_id: str, *, owned_only: bool = True
) -> list[DeckIssue]:
    """Data check of one revision. An empty list means: nothing found."""
    return validate_rows(revision_rows(store, revision_id), owned_only=owned_only)


def validate_rows(rows: Sequence[sqlite3.Row], *, owned_only: bool = True) -> list[DeckIssue]:
    """Data check of deck rows (from ``revision_rows`` or ``list_rows``)."""
    issues: list[DeckIssue] = []
    commanders = [row for row in rows if row["zone"] == "commander"]
    total = sum(int(row["quantity"]) for row in rows)
    if total != DECK_SIZE:
        issues.append(
            DeckIssue("deck_size", "error", f"{total} Karten (ein Commander-Deck hat {DECK_SIZE})")
        )
    if not 1 <= sum(int(row["quantity"]) for row in commanders) <= 2:
        issues.append(DeckIssue("commander_count", "error", "1 oder 2 Commander sind erforderlich"))
    identity: frozenset[str] = frozenset()
    for row in commanders:
        identity |= color_set(row["color_identity"])
        type_line = str(row["type_line"] or "")
        if type_line and "Legendary" not in type_line:
            issues.append(
                DeckIssue(
                    "commander_type",
                    "warning",
                    f"{row['oracle_name']}: Typzeile ist nicht legendär; die Commander-Eignung "
                    "entscheidet der Regelkern",
                    row["card_id"],
                )
            )
    per_card: dict[str, int] = {}
    per_name: dict[str, int] = {}
    for row in rows:
        per_card[row["card_id"]] = per_card.get(row["card_id"], 0) + int(row["quantity"])
        # a planned purchase and its later collection entry are one card under two ids
        named = str(row["oracle_name"])
        per_name[named] = per_name.get(named, 0) + int(row["quantity"])
    seen: set[str] = set()
    for row in rows:
        card_id = str(row["card_id"])
        name = str(row["oracle_name"])
        if card_id in seen:
            continue
        seen.add(card_id)
        quantity = per_card[card_id]
        if commanders and not color_set(row["color_identity"]) <= identity:
            issues.append(
                DeckIssue(
                    "color_identity",
                    "error",
                    f"{name}: außerhalb der Farbidentität des Commanders",
                    card_id,
                )
            )
        limit = copy_limit(row["is_basic_land"], row["oracle_text"])
        copies = per_name.pop(name, 0)  # named once, also with two ids
        if limit is not None and copies > limit:
            issues.append(
                DeckIssue("singleton", "error", f"{name}: {copies} Kopien im Deck", card_id)
            )
        legal = row["commander_legal"]
        if legal is None:
            issues.append(
                DeckIssue(
                    "legality_unknown", "warning", f"{name}: Commander-Legalität unbekannt", card_id
                )
            )
        elif not legal:
            issues.append(
                DeckIssue("not_legal", "error", f"{name}: in Commander nicht legal", card_id)
            )
        if owned_only:
            available = row["available_lower_bound"]
            if available is None:
                issues.append(
                    DeckIssue("not_owned", "error", f"{name}: nicht in deiner Sammlung", card_id)
                )
            elif quantity > int(available):
                issues.append(
                    DeckIssue(
                        "not_available",
                        "error",
                        f"{name}: {quantity} benötigt, {available} frei"
                        + (f" ({row['reserved']} reserviert)" if row["reserved"] else ""),
                        card_id,
                    )
                )
    return issues


def lab_snapshot(
    store: StudioStore, revision_id: str, *, name: str | None = None
) -> dict[str, object]:
    """The revision in the on-disk deck snapshot format of ``DECKBAU_INTERFACE.md``."""
    rows = revision_rows(store, revision_id)
    header = store.connection.execute(
        "SELECT d.deck_id, d.name, r.deck_hash FROM deck_revision r JOIN deck d USING (deck_id) "
        "WHERE r.revision_id = ?",
        (revision_id,),
    ).fetchone()
    if header is None:
        # card rows without their revision: not a revision, like an unknown id (404, not 500)
        raise KeyError(revision_id)
    commanders = [str(row["engine_name"]) for row in rows if row["zone"] == "commander"]
    return {
        "deck_id": str(header["deck_id"]),
        "name": name or str(header["name"]),
        "studio_revision_id": revision_id,
        "studio_deck_hash": str(header["deck_hash"]),
        "commander": {
            "commanders": commanders,
            "uses_partner": len(commanders) > 1,
            "commander_identity_override": None,
        },
        "cards": [
            {
                "oracle_name": str(row["engine_name"]),
                "quantity": int(row["quantity"]),
                "zone": str(row["zone"]),
            }
            for row in rows
        ],
    }


DECKS_DIR = Path(__file__).resolve().parents[3] / "data" / "decks"

# A companion starts outside the 100 cards.
_SKIPPED_SECTIONS = frozenset(
    {"sideboard", "maybe", "maybeboard", "companion", "cuts", "considering"}
)
# Categories are freely named: "Tokens" or "Cuts" there is a role of a main-deck card.
_SIDE_CATEGORIES = frozenset({"sideboard", "maybe", "maybeboard"})
_ACTIVE_SECTIONS = frozenset({"commander", "commanders", "deck", "main", "mainboard", "maindeck"})
_TYPE_HEADERS = frozenset(
    [
        "creature",
        "creatures",
        "instant",
        "instants",
        "sorcery",
        "sorceries",
        "artifact",
        "artifacts",
        "enchantment",
        "enchantments",
        "planeswalker",
        "planeswalkers",
        "battle",
        "battles",
        "land",
        "lands",
        "token",
        "tokens",
    ]
)
_HEADER_COUNT_RE = re.compile(r"\(\s*\d{1,4}(?:\s+cards?)?\s*\)$", re.IGNORECASE)
_CATEGORY_RE = re.compile(r"\[([^\[\]]*)\]")
_CSV_QTY_COLS = ("count", "quantity", "qty", "tradelist count")
_CSV_NAME_COLS = ("name", "card name", "card")
_CSV_SECTION_COLS = ("section", "board", "zone", "category", "categories")


def _section_name(line: str) -> str:
    """``//Sideboard``, ``[Sideboard]``, ``Sideboard (1)`` and ``Sideboard:`` as ``sideboard``."""
    name = line.strip().removeprefix("//").lstrip("#").strip()
    if name.startswith("[") and name.endswith("]"):
        name = name[1:-1].strip()
    name = _HEADER_COUNT_RE.sub("", name.rstrip(":").strip())
    return name.strip().rstrip(":").strip().casefold()


def _names_side_section(categories: str) -> bool:
    """Whether a category list (``Maybeboard{noDeck}{noPrice},Removal``) names a side section."""
    return any(
        "{nodeck}" in part.casefold()
        or part.split("{")[0].strip(" \t[]").casefold() in _SIDE_CATEGORIES
        for part in categories.split(",")
    )


def repo_deck_file_for_commander(
    commander_names: Sequence[str], *, decks_dir: Path | None = None
) -> Path | None:
    """Return the checked-in ``<slug>_current.txt`` file for ``commander_names``, if present."""
    folder = decks_dir if decks_dir is not None else DECKS_DIR
    if not commander_names or not folder.is_dir():
        return None
    first = commander_names[0].split(",")[0].strip().casefold()
    slug = "".join(ch if ch.isalnum() else "_" for ch in first).strip("_")
    if not slug:
        return None
    candidate = folder / f"{slug}_current.txt"
    return candidate if candidate.is_file() else None


def baseline_decks_for_commander(
    commander_names: Sequence[str], *, decks_dir: Path | None = None
) -> list[dict[str, object]]:
    """Available read-only repository baseline deck files for ``commander_names``."""
    path = repo_deck_file_for_commander(commander_names, decks_dir=decks_dir)
    if path is None:
        return []
    stem = path.stem
    return [
        {
            "revision_id": f"repo:{stem}",
            "label": f"{path.name} (Repo-Stand)",
            "file": path.name,
        }
    ]


_MAX_LINE_CHARS = 300
_MAX_STRIP_PASSES = 8
_TYPO_TRANSLATION = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u02bc": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00a0": " ",
        "\u202f": " ",
        "\u200b": None,
        "\u200c": None,
        "\u200d": None,
        "\u2060": None,
        "\ufeff": None,
    }
)
_DASH_TRANSLATION = str.maketrans(
    {"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-"}
)
_CURRENCY = (
    r"(?:US\$|CA\$|A\$|[$\u20ac\u00a3\u00a5]"
    r"|(?<![A-Za-z])(?:USD|EUR|EURO|GBP|JPY|CHF|CAD|AUD|SEK|NOK|DKK|PLN|CNY|RMB)(?![A-Za-z]))"
)
# One start per digit run (lookbehind) and a possessive tail keep the scan linear.
_NUMBER = r"(?<![\d.,'])\d+(?:[.,']\d+|\u0020\d{3}(?!\d))*+"
# A number before a currency belongs to that currency only when no further digit follows it:
# in "Sol Ring 1 $1.20" the "$" opens the next amount and the lone 1 stays part of the name.
_AMOUNT = rf"(?:{_CURRENCY}\s*{_NUMBER}|{_NUMBER}\s*{_CURRENCY}(?!\s*\d))"
_AMOUNT_RE = re.compile(rf"\(\s*{_AMOUNT}\s*\)|{_AMOUNT}", re.IGNORECASE)


def _scrub_amounts(text: str) -> str:
    """Remove every amount token; applied to all text that is returned to the caller."""
    return _AMOUNT_RE.sub("", text)


def _tidy(text: str) -> str:
    return " ".join(text.split()).strip(" \t-\u2010\u2011\u2012\u2013\u2014,;:/|")


def _clean_raw(line: str) -> str:
    return " ".join(_scrub_amounts(line[:_MAX_LINE_CHARS]).split())


_DECORATOR_RES = (
    re.compile(r"\s*\*+[A-Za-z0-9]+\*+\s*$"),
    re.compile(r"\s*\[[^\]]*\]\s*$"),
    re.compile(r"\s*\{[^}]*\}\s*$"),
    re.compile(r"\s*\^[^^]*\^\s*$"),
    re.compile(r"\s+#[^#]*$"),
    re.compile(r"\s+\([A-Za-z0-9]{2,6}\)(?:\s+[\w\u2605\u2020-]+)?\s*$"),
)


def _strip_decklist_decorators(raw_name: str) -> str:
    name = raw_name.strip()
    # Strip trailing Archidekt/Moxfield/Arena markers in any order: *CMDR*, *F*, [Cat], {tag}, ^...^, #tag, (SET) 123.
    # Bounded number of passes on a length-capped name keeps the work linear in the input.
    for _ in range(_MAX_STRIP_PASSES):
        prev = name
        for pattern in _DECORATOR_RES:
            name = pattern.sub("", name)
        name = name.strip()
        if name == prev:
            break
    return name
