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

from .german_names import load_german_names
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
MAX_PRIMER_CHARS = 50_000


def get_deck_primer(store: StudioStore, deck_id: str) -> dict[str, object]:
    """Return the stored Markdown primer for ``deck_id`` (bound to deck, survives new revisions)."""
    db = store.connection
    deck_row = db.execute("SELECT 1 FROM deck WHERE deck_id = ?", (deck_id,)).fetchone()
    if deck_row is None:
        raise KeyError(deck_id)
    row = db.execute(
        "SELECT content, updated_at FROM deck_primer WHERE deck_id = ?",
        (deck_id,),
    ).fetchone()
    if row is None:
        return {"deck_id": deck_id, "content": "", "updated_at": None}
    return {
        "deck_id": deck_id,
        "content": str(row["content"]),
        "updated_at": str(row["updated_at"]),
    }


def set_deck_primer(store: StudioStore, deck_id: str, content: str) -> dict[str, object]:
    """Store or update the Markdown primer for ``deck_id`` (capped at ``MAX_PRIMER_CHARS``)."""
    db = store.connection
    deck_row = db.execute("SELECT 1 FROM deck WHERE deck_id = ?", (deck_id,)).fetchone()
    if deck_row is None:
        raise KeyError(deck_id)
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    if len(normalized) > MAX_PRIMER_CHARS:
        raise ValueError(
            f"Primer zu lang: {len(normalized)} Zeichen (höchstens {MAX_PRIMER_CHARS} erlaubt)"
        )
    ts = now_utc()
    with db:
        db.execute(
            "INSERT INTO deck_primer(deck_id, content, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(deck_id) DO UPDATE SET content = excluded.content, "
            "updated_at = excluded.updated_at",
            (deck_id, normalized, ts),
        )
    return {"deck_id": deck_id, "content": normalized, "updated_at": ts}


def format_primer_comments(primer: str) -> list[str]:
    """Format a Markdown primer as ``//``-prefixed comment lines for decklist text export."""
    clean = primer.strip()
    if not clean:
        return []
    out = ["// Primer:"]
    # the parser's own line splitting: a U+2028 must not start an uncommented line
    for line in clean.splitlines():
        stripped = line.rstrip()
        out.append(f"// {stripped}" if stripped else "//")
    out.append("")
    return out


def export_text(rows: Iterable[sqlite3.Row], text_format: str, *, primer: str = "") -> str:
    """The list as text with the commander zone marked, names exactly as the store holds them.

    ``plain``: ``n Name`` per line, the commander first. ``moxfield``: the block
    ``Commander`` / ``Deck`` that the list import reads (also Moxfield and Archidekt text
    imports). Order is fixed: commander zone first, then name; equal names are summed.
    When ``primer`` is non-empty, it is prepended as ``//`` comment lines so
    ``parse_decklist_text`` ignores it on re-import.
    Raises ``ValueError`` for an unknown format.
    """
    if text_format not in EXPORT_TEXT_FORMATS:
        raise ValueError(text_format)
    header = format_primer_comments(primer)
    zones: dict[str, dict[str, int]] = {"commander": {}, "main": {}}
    for row in rows:
        zone = zones["commander" if row["zone"] == "commander" else "main"]
        name = str(row["oracle_name"])
        zone[name] = zone.get(name, 0) + int(row["quantity"])
    commander = [f"{qty} {name}" for name, qty in sorted(zones["commander"].items())]
    deck = [f"{qty} {name}" for name, qty in sorted(zones["main"].items())]
    if text_format == "plain":
        return "\n".join([*header, *commander, *deck]) + "\n"
    return "\n".join([*header, "Commander", *commander, "", "Deck", *deck]) + "\n"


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


_DECKS_DIR = Path(__file__).resolve().parents[3] / "data" / "decks"

_SECTION_HEADERS = frozenset(
    {
        "commander",
        "commander:",
        "commanders",
        "commanders:",
        "deck",
        "deck:",
        "main",
        "main:",
        "mainboard",
        "mainboard:",
        "maindeck",
        "maindeck:",
        "sideboard",
        "sideboard:",
        "maybeboard",
        "maybeboard:",
        "companion",
        "companion:",
        "cuts",
        "cuts:",
    }
)
# A companion starts outside the 100 cards.
_SKIPPED_SECTIONS = frozenset(
    {"sideboard", "maybe", "maybeboard", "companion", "cuts", "considering"}
)
# Categories are freely named: "Tokens" or "Cuts" there is a role of a main-deck card.
_SIDE_CATEGORIES = frozenset({"sideboard", "maybe", "maybeboard"})
_SIDEBOARD_ANNOTATION = "Sideboard-Zeile übersprungen (nicht im Deck)"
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
_PRIMER_COMMENT = "// Primer:"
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
    folder = decks_dir if decks_dir is not None else _DECKS_DIR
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


def _collection_lookup(
    store: StudioStore,
) -> tuple[dict[str, dict[str, object]], dict[str, dict[str, object]]]:
    """Name lookup across collection cards (`card_fact` + `inventory`) and public cards (`scryfall_card`)."""
    coll: dict[str, dict[str, object]] = {}
    for row in store.connection.execute(
        "SELECT c.card_id, c.oracle_id, c.oracle_name, c.engine_name, c.color_identity, "
        "c.commander_legal, i.available_lower_bound "
        "FROM card_fact c JOIN inventory i USING (card_id)"
    ):
        info: dict[str, object] = {
            "card_id": str(row["card_id"]),
            "oracle_id": str(row["oracle_id"]) if row["oracle_id"] else "",
            "name": str(row["oracle_name"]),
            "color_identity": str(row["color_identity"] or ""),
            "commander_legal": row["commander_legal"],
            "available": int(row["available_lower_bound"] or 0),
        }
        coll[str(row["oracle_name"]).casefold()] = info
        if row["engine_name"]:
            coll.setdefault(str(row["engine_name"]).casefold(), info)
        for face in str(row["oracle_name"]).split(" // "):
            coll.setdefault(face.strip().casefold(), info)
    public: dict[str, dict[str, object]] = {}
    for row in store.connection.execute(
        "SELECT oracle_id, name, front_name, color_identity, commander_legality FROM scryfall_card"
    ):
        pinfo: dict[str, object] = {
            "oracle_id": str(row["oracle_id"]) if row["oracle_id"] else "",
            "name": str(row["name"]),
            "color_identity": str(row["color_identity"] or ""),
            "commander_legal": 1 if row["commander_legality"] == "legal" else 0,
        }
        public[str(row["name"]).casefold()] = pinfo
        if row["front_name"]:
            public.setdefault(str(row["front_name"]).casefold(), pinfo)
        for face in str(row["name"]).split(" // ")[1:]:
            public.setdefault(face.strip().casefold(), pinfo)
    return coll, public


def _detect_format(lines: list[str]) -> str:
    if not lines:
        return "plain"
    cleaned = [
        ln.lstrip("\ufeff")
        for ln in lines
        if ln.strip() and not ln.lstrip("\ufeff").strip().startswith(("//", "#"))
    ]
    if not cleaned:
        return "plain"
    first_nonempty = cleaned[0].strip()
    if "," in first_nonempty:
        lowered = [col.strip().strip('"').casefold() for col in first_nonempty.split(",")]
        if any(col in _CSV_NAME_COLS for col in lowered) and (len(lowered) >= 2):
            return "csv"
    has_set_paren = any(" (" in ln and ") " in ln for ln in cleaned)
    has_archidekt_cat = any("[" in ln and ln.rstrip().endswith("]") for ln in cleaned)
    has_x = any(
        ln.lstrip().split(" ", 1)[0].rstrip("xX").isdigit() and "x " in ln.lower() for ln in cleaned
    )
    if has_archidekt_cat:
        return "archidekt"
    if any("*CMDR*" in ln or "*F*" in ln for ln in cleaned):
        return "moxfield"
    if has_set_paren:
        return "arena"
    if has_x:
        return "mtgo"
    return "plain"


_MAX_LINE_CHARS = 300
_MAX_LINES = 2000
_MAX_QUANTITY = 99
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
_PRICE_ANNOTATION = "Betragsangabe (ignoriert)"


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


def resolve_repo_baseline_cards(
    store: StudioStore,
    baseline_id: str,
    commander_names: Sequence[str] | None = None,
    *,
    decks_dir: Path | None = None,
) -> list[RevisionCard]:
    """Load a checked-in ``repo:<stem>`` text decklist into ``RevisionCard`` rows (in-collection pool)."""
    if not baseline_id.startswith("repo:"):
        raise KeyError(baseline_id)
    stem = baseline_id[len("repo:") :].strip()
    if not stem or "/" in stem or "\\" in stem or "\x00" in stem or ".." in stem:
        raise KeyError(baseline_id)
    folder = decks_dir if decks_dir is not None else _DECKS_DIR
    candidate = folder / f"{stem}.txt"
    try:
        if candidate.resolve().parent != folder.resolve() or not candidate.is_file():
            raise KeyError(baseline_id)
    except OSError as error:  # e.g. over-long names: refuse like any other unknown id
        raise KeyError(baseline_id) from error
    text = candidate.read_text(encoding="utf-8")
    if not commander_names:
        # Read commander from file or infer Chulane if present
        cmd_lines: list[str] = []
        in_cmd = False
        for raw in text.splitlines():
            s = raw.strip()
            if not s:
                in_cmd = False
                continue
            low = s.casefold().rstrip(":")
            if low in {"commander", "commanders"}:
                in_cmd = True
                continue
            if low in _ACTIVE_SECTIONS | _SKIPPED_SECTIONS:
                in_cmd = False
                continue
            if in_cmd:
                parts = s.split(" ", 1)
                cmd_lines.append(_strip_decklist_decorators(parts[1] if parts[0].isdigit() else s))
        commander_names = cmd_lines
    parsed = parse_decklist_text(store, commander_names, text)
    return [
        RevisionCard(str(item["card_id"]), int(item["quantity"]), str(item["zone"]))
        for item in parsed["cards"]  # type: ignore[attr-defined]
    ]


def _hit(table: dict[str, dict[str, object]], name: str) -> dict[str, object] | None:
    return table.get(name.casefold()) or table.get(name.split(" // ")[0].strip().casefold())


def _too_long(lineno: int, line: str) -> dict[str, object]:
    tokens = _scrub_amounts(line[:_MAX_LINE_CHARS]).split(" ")
    for index in range(max(0, len(tokens) - 4), len(tokens)):
        if any(ch.isdigit() for ch in tokens[index]):
            tokens = tokens[:index]  # a cut-off amount must not leak as a stray figure
            break
    return {
        "line": lineno,
        "raw": " ".join(tokens),
        "status": "zu lang",
        "reason": f"zu lang (über {_MAX_LINE_CHARS} Zeichen)",
    }


def _bad_quantity(lineno: int, line: str) -> dict[str, object]:
    return {
        "line": lineno,
        "raw": _clean_raw(line),
        "status": "unreadable",
        "reason": f"ungültige Anzahl (erlaubt: 1 bis {_MAX_QUANTITY})",
    }


def parse_decklist_text(
    store: StudioStore,
    commander_names: Sequence[str],
    text: str,
    *,
    include_unowned: bool = False,
) -> dict[str, object]:
    """Parse decklist text (plain, Arena, MTGO, Moxfield, Archidekt, Deckstats, or CSV)
    against the commander's legal collection pool (or, with ``include_unowned=True``, against
    all legal in-identity public cards as ``scryfall:<oracle_id>``). Cards not in the
    collection or outside color identity are listed neutrally by name without any price or
    purchase wording.
    """
    import csv
    import io

    from . import builder

    identity, commander_ids = builder.commander_identity(store, commander_names)
    cmd_set = set(commander_ids)
    cmd_names_cf = {n.casefold() for n in commander_names}
    coll, public = _collection_lookup(store)
    german = load_german_names()
    coll_by_oracle = {str(i["oracle_id"]): i for i in coll.values() if i["oracle_id"]}
    public_by_oracle = {str(i["oracle_id"]): i for i in public.values() if i["oracle_id"]}
    ambiguous: list[dict[str, object]] = []
    german_lines = 0

    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.translate(_TYPO_TRANSLATION)
    lines = text.splitlines()
    if len(lines) > _MAX_LINES:
        raise ValueError(
            f"Liste zu lang: {len(lines)} Zeilen (höchstens {_MAX_LINES} erlaubt, nichts wurde gelesen)"
        )
    ignored_annotations: list[dict[str, object]] = []
    detected_format = _detect_format(lines)
    matched_qty: dict[str, int] = {}
    matched_info: dict[str, dict[str, object]] = {}
    not_in_collection: list[dict[str, object]] = []
    outside_color_identity: list[dict[str, object]] = []
    unrecognized_lines: list[dict[str, object]] = []
    not_in_collection_qty = 0
    outside_qty = 0
    skipped_section = companion = companion_read = False
    sideboard_skipped = 0

    def _note_sideboard(lineno: int) -> None:
        nonlocal sideboard_skipped
        sideboard_skipped += 1
        ignored_annotations.append({"line": lineno, "annotation": _SIDEBOARD_ANNOTATION})

    def _classify_entry(qty: int, raw_name: str, lineno: int, raw_line: str) -> None:
        nonlocal not_in_collection_qty, outside_qty, german_lines
        scrubbed = _scrub_amounts(raw_name)
        if scrubbed != raw_name:
            ignored_annotations.append({"line": lineno, "annotation": _PRICE_ANNOTATION})
            scrubbed = _tidy(scrubbed)
        name = _strip_decklist_decorators(scrubbed).translate(_DASH_TRANSLATION)
        if not name:
            unrecognized_lines.append(
                {
                    "line": lineno,
                    "raw": _clean_raw(raw_line),
                    "status": "unreadable",
                    "reason": "leerer Kartenname",
                }
            )
            return
        variants = [name]
        if len(name) >= 2 and name[0] == name[-1] == '"' and name[1:-1].strip():
            variants.append(name[1:-1].strip())
        if any(v.casefold() in cmd_names_cf for v in variants):
            return
        found = next((h for v in variants if (h := _hit(coll, v)) is not None), None)
        pub = (
            None
            if found is not None
            else next((h for v in variants if (h := _hit(public, v)) is not None), None)
        )
        german_name: str | None = None
        if found is None and pub is None:
            # Only a name no English spelling resolves is looked up as a German printed
            # name; a name that denotes several cards is reported, never guessed.
            ids = sorted(set[str]().union(*(german.oracle_ids(v) for v in variants)))
            if len(ids) > 1:
                ambiguous.append(
                    {
                        "line": lineno,
                        "name": variants[-1],
                        "quantity": qty,
                        "status": "mehrdeutig",
                        "candidates": [
                            {
                                "name": german.oracle_name(oid) or oid,
                                "card_id": (coll_by_oracle.get(oid) or {}).get("card_id"),
                            }
                            for oid in ids
                        ],
                    }
                )
                return
            if ids:
                german_lines += 1
                found = coll_by_oracle.get(ids[0])
                pub = public_by_oracle.get(ids[0])
                german_name = german.oracle_name(ids[0])
        if found is not None:
            cid = str(found["card_id"])
            if cid in cmd_set:
                return
            legal_ok = found["commander_legal"] == 1
            id_ok = color_set(str(found["color_identity"] or "")) <= identity
            if not legal_ok or not id_ok:
                outside_qty += qty
                outside_color_identity.append(
                    {
                        "name": str(found["name"]),
                        "quantity": qty,
                        "reason": "nicht in Farbidentität"
                        if not id_ok
                        else "nicht Commander-legal",
                    }
                )
                return
            matched_qty[cid] = matched_qty.get(cid, 0) + qty
            matched_info[cid] = {**found, "in_collection": True}
            return
        name = german_name or variants[-1]
        if pub is not None:
            id_ok = color_set(str(pub["color_identity"] or "")) <= identity
            legal_ok = pub["commander_legal"] == 1
            if not id_ok or not legal_ok:
                outside_qty += qty
                outside_color_identity.append(
                    {
                        "name": str(pub["name"]),
                        "quantity": qty,
                        "reason": "nicht in Farbidentität"
                        if not id_ok
                        else "nicht Commander-legal",
                    }
                )
                return
            if include_unowned and pub.get("oracle_id"):
                cid = f"scryfall:{pub['oracle_id']}"
                if cid in cmd_set:
                    return
                matched_qty[cid] = matched_qty.get(cid, 0) + qty
                matched_info[cid] = {
                    "card_id": cid,
                    "oracle_id": str(pub["oracle_id"]),
                    "name": str(pub["name"]),
                    "available": 0,
                    "in_collection": False,
                }
                return
            not_in_collection_qty += qty
            not_in_collection.append(
                {
                    "name": str(pub["name"]),
                    "quantity": qty,
                    "status": "nicht in deiner Sammlung",
                }
            )
            return
        not_in_collection_qty += qty
        not_in_collection.append(
            {
                "name": name,
                "quantity": qty,
                # Without public card data nothing can be called unknown.
                "status": "Karte unbekannt" if public else "nicht in deiner Sammlung",
            }
        )

    def _is_group(line: str) -> bool:
        """Whether a line without a quantity names a counted group and no card."""
        name = _HEADER_COUNT_RE.sub("", line).strip()
        if name == line or not name[:1].isalpha() or name.casefold().startswith("sb:"):
            return False
        name = re.sub(r"\s+[xX]\d+$", "", name)
        return not (_hit(coll, name) or _hit(public, name) or german.oracle_ids(name))

    if detected_format == "csv":
        reader = csv.reader(io.StringIO(text))
        headers: list[str] = []
        qty_idx: int | None = None
        name_idx: int | None = None
        section_columns: list[int] = []
        for lineno, row in enumerate(reader, 1):
            if not row or all(not cell.strip() for cell in row):
                continue
            if not headers:
                headers = [cell.strip().casefold() for cell in row]
                for i, h in enumerate(headers):
                    if name_idx is None and h in _CSV_NAME_COLS:
                        name_idx = i
                    elif qty_idx is None and h in _CSV_QTY_COLS:
                        qty_idx = i
                    elif h in _CSV_SECTION_COLS:
                        section_columns.append(i)
                if name_idx is None:
                    name_idx = 1 if len(headers) > 1 else 0
                continue
            if any(_names_side_section(row[i]) for i in section_columns if i < len(row)):
                _note_sideboard(lineno)
                continue
            raw_qty = row[qty_idx].strip() if qty_idx is not None and qty_idx < len(row) else "1"
            raw_name = row[name_idx].strip() if name_idx is not None and name_idx < len(row) else ""
            # Only the quantity and name cells are ever judged or echoed, never the whole row.
            joined = f"{raw_qty},{raw_name}"
            if len(joined) > _MAX_LINE_CHARS:
                unrecognized_lines.append(_too_long(lineno, joined))
                continue
            try:
                qty = int(raw_qty.rstrip("xX") or "1") if len(raw_qty) <= 8 else -1
            except ValueError:
                unrecognized_lines.append(
                    {
                        "line": lineno,
                        "raw": _clean_raw(joined),
                        "status": "unreadable",
                        "reason": "ungültige Anzahl",
                    }
                )
                continue
            if not 1 <= qty <= _MAX_QUANTITY:
                unrecognized_lines.append(_bad_quantity(lineno, joined))
                continue
            _classify_entry(qty, raw_name, lineno, joined)
    else:
        line_re = re.compile(r"^(?:([-+]?\d+)\s*[xX]?\s+)?(.+?)$")
        in_primer = False
        # Every group read as "Ramp (9)": line number, line, lines below it, cards below it.
        groups: list[tuple[int, str, list[int]]] = []
        below: list[int] = []
        for lineno, raw_line in enumerate(lines, 1):
            line = raw_line.strip()
            comment = line.startswith("//")
            # The exported primer block is free text: none of its lines is a section header.
            in_primer = comment and (in_primer or line == _PRIMER_COMMENT)
            if in_primer:
                continue
            if not line:
                # Arena sets the companion apart by a blank line; a sideboard may contain one.
                skipped_section = skipped_section and not companion_read
                continue
            header = _section_name(line) if len(line) <= _MAX_LINE_CHARS else ""
            if header in _SKIPPED_SECTIONS:
                skipped_section, companion, companion_read = True, header == "companion", False
                below = []
                continue
            # "Lands (36)" or "Ramp (9)": a group of the main deck, also below a side section.
            if _is_group(line) or header in _ACTIVE_SECTIONS | _TYPE_HEADERS:
                skipped_section = False
                below = []
                if header not in _ACTIVE_SECTIONS | _TYPE_HEADERS:
                    groups.append((lineno, line, below))
                continue
            if comment or line.startswith("#") or header in _SECTION_HEADERS:
                continue
            if len(line) > _MAX_LINE_CHARS:
                unrecognized_lines.append(_too_long(lineno, line))
                continue
            if line.lower().startswith("sb:"):
                _note_sideboard(lineno)
                continue
            if skipped_section:
                companion_read = companion
                _note_sideboard(lineno)
                continue
            m = line_re.match(line)
            below.append(int(m.group(1) or "1") if m and len(m.group(1) or "") <= 8 else 1)
            if not m:
                unrecognized_lines.append(
                    {
                        "line": lineno,
                        "raw": _clean_raw(raw_line),
                        "status": "unreadable",
                        "reason": "Format nicht erkannt",
                    }
                )
                continue
            if m.group(1) is not None and len(m.group(1)) > 8:
                unrecognized_lines.append(_bad_quantity(lineno, line))
                continue
            qty = int(m.group(1) or "1")
            if not 1 <= qty <= _MAX_QUANTITY:
                unrecognized_lines.append(_bad_quantity(lineno, line))
                continue
            raw_name = m.group(2).strip()
            if raw_name.casefold() in _SECTION_HEADERS:
                continue
            if any(_names_side_section(tag) for tag in _CATEGORY_RE.findall(raw_name)):
                _note_sideboard(lineno)
                continue
            _classify_entry(qty, raw_name, lineno, raw_line)

        # A count that fits neither the lines nor the cards below it may be a misspelt card.
        for lineno, line, quantities in groups:
            count = int(re.findall(r"\d+", line)[-1])
            if count not in (len(quantities), sum(quantities)):
                unrecognized_lines.append(
                    {
                        "line": lineno,
                        "raw": _clean_raw(line),
                        "status": "unreadable",
                        "reason": "als Gruppe gelesen, Anzahl passt nicht",
                    }
                )
        unrecognized_lines.sort(key=lambda entry: int(str(entry["line"])))

    # Return point: no returned text field may carry an amount, whatever path produced it.
    for entry in not_in_collection:
        entry["name"] = _scrub_amounts(str(entry["name"]))
    for entry in unrecognized_lines:
        entry["raw"] = _scrub_amounts(str(entry["raw"]))
        entry["reason"] = _scrub_amounts(str(entry["reason"]))

    cards = [RevisionCard(cid, 1, "commander") for cid in commander_ids] + [
        RevisionCard(cid, qty, "main") for cid, qty in matched_qty.items()
    ]
    matched_list = [
        {
            "card_id": cid,
            "name": matched_info[cid]["name"],
            "quantity": qty,
            "available": matched_info[cid]["available"],
            "in_collection": bool(matched_info[cid].get("in_collection", True)),
        }
        for cid, qty in matched_qty.items()
    ]
    in_collection_list = [entry for entry in matched_list if entry["in_collection"]]
    in_collection_qty = sum(
        qty
        for cid, qty in matched_qty.items()
        if bool(matched_info[cid].get("in_collection", True))
    )
    unowned_matched_qty = sum(
        qty
        for cid, qty in matched_qty.items()
        if not bool(matched_info[cid].get("in_collection", True))
    )
    summary: dict[str, int] = {
        "in_collection_cards": in_collection_qty,
        "not_in_collection_cards": not_in_collection_qty,
        "outside_color_identity_cards": outside_qty,
        "unrecognized_lines": len(unrecognized_lines),
        "sideboard_lines_skipped": sideboard_skipped,
    }
    if include_unowned:
        summary["matched_cards"] = sum(matched_qty.values())
        summary["unowned_matched_cards"] = unowned_matched_qty
    return {
        "detected_format": detected_format,
        "cards": [{"card_id": c.card_id, "quantity": c.quantity, "zone": c.zone} for c in cards],
        "matched": matched_list,
        "in_collection": in_collection_list,
        "not_in_collection": not_in_collection,
        "outside_color_identity": outside_color_identity,
        "ambiguous": ambiguous,
        "german_name_lines": german_lines,
        "german_names_available": german.available,
        "unrecognized_lines": unrecognized_lines,
        "ignored_annotations": ignored_annotations,
        "summary": summary,
    }


def export_deck_dossier(
    store: StudioStore,
    revision_id: str,
    *,
    base_revision_id: str | None = None,
) -> str:
    """Printable Markdown deck dossier with shape, role counts, card list, and revision changelog (#1404)."""
    from . import builder

    rev_meta = store.connection.execute(
        "SELECT r.revision_id, r.deck_id, r.parent_revision_id, r.deck_hash, r.note, r.created_at, d.name "
        "FROM deck_revision r JOIN deck d USING (deck_id) WHERE r.revision_id = ?",
        (revision_id,),
    ).fetchone()
    if rev_meta is None:
        raise KeyError(revision_id)

    rows = revision_rows(store, revision_id)
    rev_cards = [RevisionCard(str(r["card_id"]), int(r["quantity"]), str(r["zone"])) for r in rows]
    shape = builder.deck_shape(rows)
    roles_info = builder.deck_roles(store, rev_cards)
    issues = validate_rows(rows, owned_only=True)

    commanders = [str(r["oracle_name"]) for r in rows if r["zone"] == "commander"]
    lands: list[tuple[str, int]] = []
    spells: list[tuple[str, int, str]] = []
    for r in rows:
        if r["zone"] == "commander":
            continue
        name = str(r["oracle_name"])
        qty = int(r["quantity"])
        tl = str(r["type_line"] or "")
        mc = str(r["mana_cost"] or "")
        if "Land" in tl.split(" // ")[0]:
            lands.append((name, qty))
        else:
            spells.append((name, qty, mc))
    lands.sort(key=lambda x: x[0])
    spells.sort(key=lambda x: x[0])

    total_cards = sum(int(r["quantity"]) for r in rows)
    lands_count = sum(q for _, q in lands)
    nonlands_count = sum(q for _, q, _ in spells)
    avg_mv = shape.get("mana_value_known")
    avg_mv_str = (
        f"{float(str(avg_mv)):.2f}".replace(".", ",") if avg_mv is not None else "unbekannt"
    )
    if avg_mv is not None and shape.get("mana_value_unknown"):
        avg_mv_str += f" (ohne {shape['mana_value_unknown']} mit unbekanntem Wert)"
    lines = [
        f"# Deck-Dossier: {rev_meta['name']} ({rev_meta['deck_id']})",
        "",
        "> Beschreibendes Deck-Dossier (`DERIVED_DESCRIPTIVE`, kein Urteil, keine Wertung).",
        "",
        f"- **Stand (Revision):** `{revision_id}`",
        f"- **Inhalts-Hash:** `{str(rev_meta['deck_hash'])[:16]}`",
        f"- **Erstellt (UTC):** {rev_meta['created_at']}",
        f"- **Commander:** {', '.join(commanders) if commanders else 'unbekannt'}",
        f"- **Karten gesamt:** {total_cards} / {DECK_SIZE} (Länder: {lands_count}, Nichtländer: {nonlands_count}, Ø Manawert ohne Länder: {avg_mv_str})",
    ]
    if rev_meta["note"]:
        lines.append(f"- **Notiz:** {_scrub_amounts(str(rev_meta['note']))}")

    lines.extend(["", "## 1. Form- & Sammlungsprüfung"])
    if not issues:
        lines.append(
            "- Keine Abweichungen (100 Karten, Singleton, Farbidentität und Sammlungsbestand erfüllt)."
        )
    else:
        for iss in issues:
            lines.append(f"- [{iss.severity.upper()}] `{iss.code}`: {iss.message}")

    compare_id = base_revision_id or (
        str(rev_meta["parent_revision_id"]) if rev_meta["parent_revision_id"] else None
    )
    if compare_id and compare_id != revision_id:
        try:
            base_rows = revision_rows(store, compare_id)
            cur_map = {
                str(r["oracle_name"]): int(r["quantity"]) for r in rows if r["zone"] != "commander"
            }
            old_map = {
                str(r["oracle_name"]): int(r["quantity"])
                for r in base_rows
                if r["zone"] != "commander"
            }
            added = sorted(
                (n, q - old_map.get(n, 0)) for n, q in cur_map.items() if q > old_map.get(n, 0)
            )
            removed = sorted(
                (n, q - cur_map.get(n, 0)) for n, q in old_map.items() if q > cur_map.get(n, 0)
            )
            lines.extend(["", f"## 2. Änderungsprotokoll gegenüber `{compare_id}`"])
            lines.append(
                f"- **Neu im Deck (+{sum(q for _, q in added)}):** "
                + (", ".join(f"{q}x {n}" for n, q in added) if added else "keine")
            )
            lines.append(
                f"- **Entfernt (-{sum(q for _, q in removed)}):** "
                + (", ".join(f"{q}x {n}" for n, q in removed) if removed else "keine")
            )
        except KeyError:
            pass

    lines.extend(["", "## 3. Rollenabdeckung (Tagger, Mehrfachzählung möglich)"])
    main_count = sum(int(r["quantity"]) for r in rows if r["zone"] == "main")
    if roles_info:
        for role_key, cnt in sorted(roles_info.items()):
            lines.append(f"- **{role_key}:** {cnt} / {main_count} Karten")
    else:
        lines.append("- Keine Rollendaten hinterlegt.")

    lines.extend(["", "## 4. Kartenliste", "", "### Commander"])
    for c_name in commanders:
        lines.append(f"- 1 {c_name}")
    lines.extend(["", f"### Zauber ({sum(q for _, q, _ in spells)})"])
    for s_name, s_qty, s_mc in spells:
        suffix = f" ({s_mc})" if s_mc else ""
        lines.append(f"- {s_qty} {s_name}{suffix}")
    lines.extend(["", f"### Länder ({sum(q for _, q in lands)})"])
    for l_name, l_qty in lands:
        lines.append(f"- {l_qty} {l_name}")
    return "\n".join(lines) + "\n"
