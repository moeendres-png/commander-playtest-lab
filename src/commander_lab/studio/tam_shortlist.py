"""Pure TAM shortlist contract; not a store, an API, or a deck action.

The future server adapter must independently verify a sole-Tam saved variant
and the exact current draft, if any, in the same transaction as the write.
The selected Oracle ID must be confirmed by the Finder's canonical parent
lookup. Neither an authority object nor a UUID shape proves those facts by
itself. The browser also owns its load/intent epoch; a round trip away from
and back to the same persisted view cannot be detected from storage alone.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal, TypeGuard

Marker = Literal["interesting", "test", "consider_buying"]
_MARKERS: frozenset[str] = frozenset({"interesting", "test", "consider_buying"})
_ORACLE_ID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
_INVALID_KEY = re.compile(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]")
_DRAFT_STAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)"
)


class ShortlistRefused(ValueError):
    """Fixed refusal code, containing no scope, card, or stored data."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class VariantView:
    deck_id: str
    branch: str
    revision_id: str
    draft_stamp: str  # Explicit empty string if no persisted draft exists.


@dataclass(frozen=True, slots=True)
class VariantAuthority:
    """Independent server facts for a verified current sole-Tam view, not request data."""

    view: VariantView
    revision_deck_id: str
    draft_base_revision_id: str | None


@dataclass(frozen=True, slots=True)
class ShortlistKey:
    deck_id: str
    branch: str
    oracle_id: str  # Canonical parent, not a printing, name, or face.


@dataclass(frozen=True, slots=True)
class ShortlistEntry:
    key: ShortlistKey
    markers: frozenset[Marker] = frozenset()


@dataclass(frozen=True, slots=True)
class ShortlistChange:
    key: ShortlistKey
    marker: Marker
    enabled: bool


def _valid_key(value: object, max_len: int) -> bool:
    return (
        isinstance(value, str)
        and 1 <= len(value) <= max_len
        and bool(value.strip())
        and _INVALID_KEY.search(value) is None
    )


def _valid_stamp(value: object) -> bool:
    if not isinstance(value, str):
        return False
    if value == "":
        return True
    if len(value) > 32 or _DRAFT_STAMP.fullmatch(value) is None:
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def _valid_view(view: object) -> TypeGuard[VariantView]:
    return (
        isinstance(view, VariantView)
        and _valid_key(view.deck_id, 200)
        and _valid_key(view.branch, 120)
        and _valid_key(view.revision_id, 200)
        and _valid_stamp(view.draft_stamp)
    )


def _valid_oracle(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and len(value) == 36 and _ORACLE_ID.fullmatch(value) is not None


def _valid_marker(value: object) -> TypeGuard[Marker]:
    return isinstance(value, str) and value in _MARKERS


def plan_change(
    *,
    expected: VariantView,
    authority: VariantAuthority | None,
    oracle_id: object,
    confirmed_parent_oracle_id: str | None,
    marker: object,
    enabled: object,
) -> ShortlistChange:
    """Resolve one explicit set/clear against trusted current facts, or refuse.

    The durable key deliberately excludes revision and draft stamps; those
    guard writes without losing the shortlist when the same branch is saved.
    """
    if not _valid_view(expected):
        raise ShortlistRefused("invalid_scope")
    if not _valid_oracle(oracle_id):
        raise ShortlistRefused("invalid_card")
    if not _valid_marker(marker):
        raise ShortlistRefused("invalid_marker")
    if type(enabled) is not bool:
        raise ShortlistRefused("invalid_marker_value")
    if not isinstance(authority, VariantAuthority) or not _valid_view(authority.view):
        raise ShortlistRefused("variant_unavailable")

    current = authority.view
    if (
        current.deck_id != expected.deck_id
        or current.branch != expected.branch
        or authority.revision_deck_id != current.deck_id
        or authority.draft_base_revision_id
        != (current.revision_id if current.draft_stamp else None)
    ):
        raise ShortlistRefused("variant_unavailable")
    if current.revision_id != expected.revision_id or current.draft_stamp != expected.draft_stamp:
        raise ShortlistRefused("stale_variant")
    if not _valid_oracle(confirmed_parent_oracle_id) or confirmed_parent_oracle_id != oracle_id:
        raise ShortlistRefused("card_unavailable")

    return ShortlistChange(
        ShortlistKey(current.deck_id, current.branch, oracle_id), marker, enabled
    )


def apply_change(entry: ShortlistEntry, change: ShortlistChange) -> ShortlistEntry:
    """Apply one idempotent flag assignment without replacing unrelated flags."""
    if entry.key != change.key:
        raise ShortlistRefused("foreign_entry")
    if type(entry.markers) is not frozenset or not entry.markers <= _MARKERS:
        raise ShortlistRefused("invalid_markers")
    if not _valid_marker(change.marker):
        raise ShortlistRefused("invalid_marker")
    if type(change.enabled) is not bool:
        raise ShortlistRefused("invalid_marker_value")
    flags = entry.markers | {change.marker} if change.enabled else entry.markers - {change.marker}
    return entry if flags == entry.markers else replace(entry, markers=flags)
