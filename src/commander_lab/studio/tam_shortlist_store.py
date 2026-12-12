"""TAM shortlist DAL; reads and writes never open or prepare a Store.

Only an already authorized application-local StudioStore may call these functions.
The additive table is installed by normal StudioStore preparation; a missing
table still fails closed, and no DAL call creates or migrates it.
The existing user-state export is not extended. Stores and variants never share
marker rows, and no card quantity, price, player note or deck write belongs here.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from . import catalog, tam_abilities, tam_discovery, tam_finder_evidence, tam_guides
from .images import valid_image_url
from .store import StudioStore
from .tam_import import TAM_COMMANDER_NAME
from .tam_shortlist import (
    Marker,
    ShortlistKey,
    ShortlistRefused,
    VariantAuthority,
    VariantView,
    _valid_oracle,
    _valid_view,
    plan_change,
)

_MARKERS: tuple[Marker, ...] = ("interesting", "test", "consider_buying")
MAX_GENERATION = (1 << 53) - 1  # Exact JSON integer for the browser.
_PAGE_SCAN = 32
_MAX_DRAFT_CHARS = 200_000
_MAX_DRAFT_ROWS = 512


@dataclass(frozen=True, slots=True)
class MarkerState:
    marker: Marker
    enabled: bool
    generation: int


@dataclass(frozen=True, slots=True)
class ShortlistCard:
    oracle_id: str
    name: str
    image_front: str | None
    image_back: str | None


@dataclass(frozen=True, slots=True)
class ShortlistMarks:
    key: ShortlistKey
    states: tuple[MarkerState, ...]
    card: ShortlistCard

    @property
    def enabled(self) -> frozenset[Marker]:
        return frozenset(state.marker for state in self.states if state.enabled)

    def state_of(self, marker: Marker) -> MarkerState:
        for state in self.states:
            if state.marker == marker:
                return state
        raise ShortlistRefused("invalid_marker")


@dataclass(frozen=True, slots=True)
class ShortlistPage:
    cards: tuple[ShortlistMarks, ...]
    next_after: str | None


@contextmanager
def _transaction(store: StudioStore, *, write: bool) -> Iterator[sqlite3.Connection]:
    """Own one transaction; never commit or roll back someone else's work."""
    if not isinstance(store, StudioStore):
        raise ShortlistRefused("store_unavailable")
    db = store.connection
    try:
        if db.in_transaction:
            raise ShortlistRefused("transaction_unavailable")
        if db.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise ShortlistRefused("store_unavailable")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
    except sqlite3.Error:
        raise ShortlistRefused("store_unavailable") from None


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("duplicate key")
    return row


def _reject_json_constant(_: str) -> object:
    raise ValueError("nonfinite JSON value")


def _tam_identity(db: sqlite3.Connection) -> str:
    rows = db.execute(
        "SELECT oracle_id FROM scryfall_card WHERE name = ? LIMIT 2", (TAM_COMMANDER_NAME,)
    ).fetchall()
    if len(rows) != 1 or not _valid_oracle(rows[0][0]):
        raise ShortlistRefused("variant_unavailable")
    identity: str = rows[0][0]
    return identity


def _sole_tam(
    db: sqlite3.Connection, rows: list[tuple[object, object]], tam_oracle_id: str
) -> bool:
    if len(rows) != 1:
        return False
    card_id, quantity = rows[0]
    if not isinstance(card_id, str) or type(quantity) is not int or quantity != 1:
        return False
    row = db.execute("SELECT oracle_id FROM card WHERE card_id = ?", (card_id,)).fetchone()
    return row[0] == tam_oracle_id if row is not None else card_id == f"scryfall:{tam_oracle_id}"


def _draft_tam(db: sqlite3.Connection, raw: object, tam_id: str) -> bool:
    if not isinstance(raw, str):
        return False
    try:
        entries = json.loads(
            raw, object_pairs_hook=_unique_pairs, parse_constant=_reject_json_constant
        )
    except (ValueError, RecursionError):
        return False
    if not isinstance(entries, list) or len(entries) > _MAX_DRAFT_ROWS:
        return False
    commanders: list[tuple[object, object]] = []
    for item in entries:
        if not isinstance(item, dict):
            return False
        card_id, zone, quantity = item.get("card_id"), item.get("zone"), item.get("quantity")
        if (
            not isinstance(card_id, str)
            or not card_id
            or zone not in ("main", "commander")
            or type(quantity) is not int
            or quantity <= 0
        ):
            return False
        if zone == "commander":
            commanders.append((card_id, quantity))
    return _sole_tam(db, commanders, tam_id)


def _verified_variant(
    db: sqlite3.Connection, expected: VariantView
) -> tuple[VariantAuthority, str]:
    if not _valid_view(expected):
        raise ShortlistRefused("invalid_scope")
    tam_id = _tam_identity(db)
    head = db.execute(
        "SELECT r.revision_id, r.deck_id FROM deck_branch b "
        "JOIN deck d ON d.deck_id = b.deck_id "
        "JOIN deck_revision r ON r.revision_id = b.revision_id AND r.deck_id = b.deck_id "
        "WHERE b.deck_id = ? AND b.branch = ?",
        (expected.deck_id, expected.branch),
    ).fetchone()
    if head is None:
        raise ShortlistRefused("variant_unavailable")
    revision, owner = head
    commander_rows = [
        (row[0], row[1])
        for row in db.execute(
            "SELECT card_id, quantity FROM deck_revision_card WHERE revision_id = ? "
            "AND zone = 'commander' LIMIT 2",
            (revision,),
        ).fetchall()
    ]
    if not _sole_tam(db, commander_rows, tam_id):
        raise ShortlistRefused("variant_unavailable")
    draft = db.execute(
        "SELECT CASE WHEN length(CAST(cards AS BLOB)) <= ? THEN cards END, base_revision_id, updated_at "
        "FROM deck_draft WHERE deck_id = ? AND branch = ?",
        (_MAX_DRAFT_CHARS, expected.deck_id, expected.branch),
    ).fetchone()
    stamp, draft_base = "", None
    if draft is not None:
        payload, draft_base, stamp = draft
        if draft_base != revision or not stamp or not _draft_tam(db, payload, tam_id):
            raise ShortlistRefused("variant_unavailable")
    current = VariantView(expected.deck_id, expected.branch, revision, stamp)
    if not _valid_view(current):
        raise ShortlistRefused("variant_unavailable")
    if current.revision_id != expected.revision_id or current.draft_stamp != expected.draft_stamp:
        raise ShortlistRefused("stale_variant")
    return VariantAuthority(current, owner, draft_base), tam_id


def _authority(db: sqlite3.Connection, expected: VariantView) -> VariantAuthority:
    return _verified_variant(db, expected)[0]


def discovery_authority(db: sqlite3.Connection, expected: VariantView) -> str:
    """Return sole Tam's ID under the identical strict shortlist variant authority."""
    try:
        return _verified_variant(db, expected)[1]
    except ShortlistRefused as error:
        raise tam_finder_evidence.ScopeError from error


def _safe_image(address: object) -> str | None:
    if (
        not isinstance(address, str)
        or len(address) > 2048
        or any(ord(char) < 33 or ord(char) == 127 for char in address)
    ):
        return None
    try:
        vetted = valid_image_url(address)
        parts = urlsplit(address)
        if vetted is not None and parts.username is None and parts.port in (None, 443):
            return vetted
    except ValueError:
        pass
    return None


def _confirmed_card(
    db: sqlite3.Connection,
    oracle_id: str,
    *,
    include_catalog: bool = True,
    existing_draft_parent: bool = False,
) -> ShortlistCard:
    """Exact parent of a printed ability or an eligible Discovery card."""
    row = db.execute(
        "SELECT name, type_line, layout, oracle_text, image_front, image_back, mana_cost "
        "FROM scryfall_card "
        "WHERE oracle_id = ? AND commander_legality = 'legal' "
        "AND length(name) <= 256 AND length(oracle_text) <= ?",
        (oracle_id, tam_abilities._TEXT_LIMIT),
    ).fetchone()
    if row is not None:
        name, kind, layout, rules, front, back, cost = row
        if not (
            isinstance(name, str)
            and isinstance(kind, str)
            and isinstance(layout, str)
            and isinstance(rules, str)
            and layout not in catalog._SKIPPED_LAYOUTS
            and not tam_discovery._combined_meld(oracle_id, name, layout, cost)
            and tam_discovery._meld_has_deck_front(name, kind, layout, cost)
        ):
            raise ShortlistRefused("card_unavailable")
        agrees = tam_discovery._catalog_identity_agrees(db, oracle_id, name)
        legacy_draft = (
            existing_draft_parent and tam_finder_evidence._unique_canonical(db, name) == oracle_id
        )
        faces = tam_abilities._face_texts(name, kind.split(" // "), rules, layout) or []
        if (agrees or legacy_draft) and any(
            match is not None and line[match.end() :].strip()
            for _, text in faces
            for line in text.split("\n")
            if (match := tam_abilities._LOYALTY.match(line)) is not None
        ):
            return ShortlistCard(oracle_id, name, _safe_image(front), _safe_image(back))
        if not agrees:
            raise ShortlistRefused("card_unavailable")
        tam_id = _tam_identity(db)
        classified = tam_discovery.card_summary(
            db, oracle_id, tam_id, include_catalog=include_catalog
        )
        if not include_catalog and classified is None and oracle_id != tam_id:
            classified = tam_discovery.card_summary(
                db, oracle_id, tam_id, tam_guides.load_notes(db, oracle_id=oracle_id)
            )
        if classified is not None:
            return ShortlistCard(oracle_id, name, _safe_image(front), _safe_image(back))
    raise ShortlistRefused("card_unavailable")


def permits_selected_purchase(db: sqlite3.Connection, oracle_id: str) -> bool:
    """The general catalogue and its markers do not grant price or budget access."""
    try:
        _confirmed_card(db, oracle_id, include_catalog=False)
    except ShortlistRefused as error:
        if error.code != "card_unavailable":
            raise
        return False
    return True


def _validate_target(expected: VariantView, oracle_id: object) -> None:
    if not _valid_view(expected):
        raise ShortlistRefused("invalid_scope")
    if not _valid_oracle(oracle_id):
        raise ShortlistRefused("invalid_card")


def _slot(db: sqlite3.Connection, key: ShortlistKey, marker: Marker) -> MarkerState:
    row = db.execute(
        "SELECT enabled, generation FROM tam_shortlist_marker_event "
        "WHERE deck_id = ? AND branch = ? AND oracle_id = ? AND marker = ? "
        "ORDER BY generation DESC LIMIT 1",
        (key.deck_id, key.branch, key.oracle_id, marker),
    ).fetchone()
    if row is None:
        return MarkerState(marker, False, 0)
    enabled, generation = row
    if (
        type(enabled) is not int
        or enabled not in (0, 1)
        or type(generation) is not int
        or not 1 <= generation <= MAX_GENERATION
    ):
        raise ShortlistRefused("store_unavailable")
    return MarkerState(marker, bool(enabled), generation)


def _marks(
    db: sqlite3.Connection,
    expected: VariantView,
    oracle_id: str,
    *,
    existing_draft_parent: bool = False,
) -> ShortlistMarks:
    authority = _authority(db, expected)
    card = _confirmed_card(db, oracle_id, existing_draft_parent=existing_draft_parent)
    key = ShortlistKey(authority.view.deck_id, authority.view.branch, card.oracle_id)
    return ShortlistMarks(key, tuple(_slot(db, key, marker) for marker in _MARKERS), card)


def draft_collection_card(
    db: sqlite3.Connection, *, expected: VariantView, oracle_id: str
) -> tuple[str, str]:
    """Resolve the current marked card's local ID and full canonical name under the write lock.

    This guard never writes. The builder remains responsible for eligibility,
    duplicate checking and changing the draft.
    """
    if not db.in_transaction or db.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        raise ShortlistRefused("transaction_unavailable")
    _validate_target(expected, oracle_id)
    # Preserve the legacy printed-Walker parent handoff. The Builder validates
    # the working list and collection identity independently under this lock.
    # Catalog-only identities never take that legacy branch.
    marks = _marks(db, expected, oracle_id, existing_draft_parent=True)
    if not marks.enabled:
        raise ShortlistRefused("card_not_shortlisted")
    rows = db.execute(
        "SELECT c.card_id FROM card c JOIN inventory i USING (card_id) "
        "WHERE c.oracle_id = ? LIMIT 2",
        (oracle_id,),
    ).fetchall()
    if len(rows) > 1:
        raise ShortlistRefused("card_unavailable")
    # The canonical ID can already be in the draft even without a collection
    # row. Let the editor see that duplicate before it refuses an unowned add.
    card_id = str(rows[0][0]) if rows else f"scryfall:{oracle_id}"
    return card_id, marks.card.name


def get_marks(store: StudioStore, *, expected: VariantView, oracle_id: str) -> ShortlistMarks:
    """Read the three current flags for one scoped canonical Finder parent."""
    _validate_target(expected, oracle_id)
    with _transaction(store, write=False) as db:
        return _marks(db, expected, oracle_id)


@contextmanager
def read_selected_marks(
    directory: str | Path | None, *, expected: VariantView, oracle_id: str
) -> Iterator[tuple[sqlite3.Connection, ShortlistMarks]]:
    """Authorize the opened card on an existing read-only store; never prepare or mutate it."""
    _validate_target(expected, oracle_id)
    try:
        with tam_finder_evidence.read_snapshot(directory) as db:
            yield db, _marks(db, expected, oracle_id)
    except (sqlite3.Error, OSError, RuntimeError):
        raise ShortlistRefused("store_unavailable") from None


def list_marks(store: StudioStore, *, expected: VariantView, after: str = "") -> ShortlistPage:
    """Bounded keyset page; only active, still eligible canonical cards are exposed."""
    if not _valid_view(expected):
        raise ShortlistRefused("invalid_scope")
    if after != "" and not _valid_oracle(after):
        raise ShortlistRefused("invalid_card")
    with _transaction(store, write=False) as db:
        authority = _authority(db, expected)
        view = authority.view
        rows = db.execute(
            "SELECT DISTINCT oracle_id FROM tam_shortlist_marker_event "
            "WHERE deck_id = ? AND branch = ? AND oracle_id > ? ORDER BY oracle_id LIMIT ?",
            (view.deck_id, view.branch, after, _PAGE_SCAN + 1),
        ).fetchall()
        found = []
        cursor = None
        for row in rows[:_PAGE_SCAN]:
            oracle = row[0]
            if not _valid_oracle(oracle):
                raise ShortlistRefused("store_unavailable")
            cursor = oracle
            key = ShortlistKey(view.deck_id, view.branch, oracle)
            states = tuple(_slot(db, key, marker) for marker in _MARKERS)
            if not any(state.enabled for state in states):
                continue
            try:
                card = _confirmed_card(db, oracle)
            except ShortlistRefused:
                continue  # The old mark is dormant, not evidence that the card still qualifies.
            found.append(ShortlistMarks(key, states, card))
        return ShortlistPage(tuple(found), cursor if len(rows) > _PAGE_SCAN else None)


def set_marker(
    store: StudioStore,
    *,
    expected: VariantView,
    oracle_id: str,
    marker: object,
    enabled: object,
    expected_generation: object,
) -> MarkerState:
    """Compare scope and per-marker generation before considering idempotence.

    A retry against an older generation must re-read, even if its requested
    value now matches. Only genuine state changes append a row.
    """
    _validate_target(expected, oracle_id)
    if type(expected_generation) is not int or not 0 <= expected_generation <= MAX_GENERATION:
        raise ShortlistRefused("invalid_marker_generation")
    with _transaction(store, write=True) as db:
        authority = _authority(db, expected)
        change = plan_change(
            expected=expected,
            authority=authority,
            oracle_id=oracle_id,
            confirmed_parent_oracle_id=_confirmed_card(db, oracle_id).oracle_id,
            marker=marker,
            enabled=enabled,
        )
        current = _slot(db, change.key, change.marker)
        if current.generation != expected_generation:
            raise ShortlistRefused("stale_marker")
        if current.enabled == change.enabled:
            return current
        if current.generation == MAX_GENERATION:
            raise ShortlistRefused("invalid_marker_generation")
        chosen = MarkerState(change.marker, change.enabled, current.generation + 1)
        db.execute(
            "INSERT INTO tam_shortlist_marker_event (deck_id, branch, oracle_id, marker, generation, enabled) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                change.key.deck_id,
                change.key.branch,
                change.key.oracle_id,
                chosen.marker,
                chosen.generation,
                int(chosen.enabled),
            ),
        )
        return chosen
