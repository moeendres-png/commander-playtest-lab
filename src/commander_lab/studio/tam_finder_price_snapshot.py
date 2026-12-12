"""Parse the owner-supplied, local Scryfall EUR Finder snapshot (#2239).

This adapter does not read paths, fetch, persist, grant access, or compare prices. A caller
must first enforce owner-local access and supply the permitted current Finder Oracle IDs.
The archive is an estimate, never a native Cardmarket Price Guide or a seller quote.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from types import MappingProxyType
from typing import Literal

MAX_BYTES = 4 * 1024 * 1024
MAX_ROWS = 5_000
_MAX_NUMBER_CHARS = 24
_BAD_NUMBER = object()
_FINDER_SOURCE = "Scryfall (Cardmarket-Trend EUR)"
_FINDER_PRICE = "guenstigste Variante (Cardmarket-Trend)"
_NONCARD_PRICE_FIELDS = (
    "oracle_id",
    "oracle_name",
    "eur_preis",
    "eur_median_printings",
    "variante",
    "set",
    "sammlernummer",
)
_ORACLE = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
_BULK_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])",
    flags=re.ASCII,
)
_SET = re.compile(r"[A-Za-z0-9]{2,8}")
_COLLECTOR = re.compile(r"[0-9A-Za-z\u2605\u2020.-]{1,16}")


@dataclass(frozen=True, slots=True)
class FinderEstimate:
    eur_cents: int
    finish: Literal["nonfoil", "foil_fallback"]
    archive_set_code: str
    archive_collector_number: str


@dataclass(frozen=True, slots=True)
class FinderPriceSnapshot:
    """One exact input hash and as-of; no raw names, quantities or purchase data."""

    as_of: datetime
    file_sha256: str
    candidate_count: int
    _estimates: Mapping[str, FinderEstimate]

    def _freshness(self, now: datetime) -> Literal["current", "stale", "future"]:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("coverage requires timezone-aware current time")
        if now < self.as_of:
            return "future"
        return "stale" if now - self.as_of > timedelta(days=14) else "current"

    def estimate(self, oracle_id: str, *, now: datetime) -> FinderEstimate | None:
        return self._estimates.get(oracle_id) if self._freshness(now) == "current" else None

    def lower_nonfoil_estimate(
        self, reference_id: str, alternative_id: str, *, now: datetime
    ) -> bool:
        """Price-only predicate. The caller must separately require a verified equal card job."""
        reference = self.estimate(reference_id, now=now)
        alternative = self.estimate(alternative_id, now=now)
        return (
            reference is not None
            and alternative is not None
            and reference.finish == alternative.finish == "nonfoil"
            and alternative.eur_cents < reference.eur_cents
        )

    def coverage(self, *, now: datetime) -> tuple[int, int, Literal["current", "stale", "future"]]:
        state = self._freshness(now)
        return len(self._estimates) if state == "current" else 0, self.candidate_count, state


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Finder snapshot has a duplicate JSON key")
        result[key] = value
    return result


def _bounded_number(raw: str) -> object:
    # Bound coefficients before constructing Decimal; the price range check then bounds scale
    # before the exact cents conversion. Keep bad literals distinguishable from JSON null.
    if len(raw) > _MAX_NUMBER_CHARS:
        return _BAD_NUMBER
    try:
        return Decimal(raw)
    except InvalidOperation:
        return _BAD_NUMBER


def _timestamp(value: object) -> datetime:
    if not isinstance(value, str) or _BULK_TIMESTAMP.fullmatch(value) is None:
        raise ValueError("Finder bulk timestamp is not a valid timezone-aware ISO instant")
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except (ValueError, OverflowError):
        raise ValueError(
            "Finder bulk timestamp is not a valid timezone-aware ISO instant"
        ) from None


def _estimate(row: dict[str, object]) -> FinderEstimate | None:
    if row.get("status") != "karte" or row.get("preisart") != _FINDER_PRICE:
        return None
    price = row.get("eur_preis")
    finish = row.get("variante")
    set_code = row.get("set")
    collector = row.get("sammlernummer")
    if (
        not isinstance(price, Decimal)
        or finish not in ("nonfoil", "foil (kein Nonfoil-Trend)")
        or not isinstance(set_code, str)
        or not _SET.fullmatch(set_code)
        or not isinstance(collector, str)
        or not _COLLECTOR.fullmatch(collector)
    ):
        return None
    if not price.is_finite() or not Decimal("0.01") <= price <= 1_000_000:
        return None
    numerator, denominator = price.as_integer_ratio()
    cents, fraction = divmod(numerator * 100, denominator)
    if fraction:
        return None
    return FinderEstimate(
        cents,
        "nonfoil" if finish == "nonfoil" else "foil_fallback",
        set_code.lower(),
        collector,
    )


def parse_finder_price_snapshot(
    data: bytes, *, eligible_oracle_ids: Collection[str]
) -> FinderPriceSnapshot:
    """Project one owner-local Finder export without expanding the caller's Oracle scope.

    Missing, invalid and conflicting per-card values remain unknown; a mixed source/stand,
    malformed document or collection-price (different schema) must not be used.
    """
    if len(data) > MAX_BYTES:
        raise ValueError("Finder snapshot exceeds the local import byte limit")
    try:
        records: object = json.loads(
            data,
            parse_int=_bounded_number,
            parse_float=_bounded_number,
            parse_constant=_bounded_number,
            object_pairs_hook=_unique_fields,
        )
    except RecursionError:
        raise ValueError("Finder snapshot JSON nesting exceeds the local import limit") from None
    if not isinstance(records, list) or not records or len(records) > MAX_ROWS:
        raise ValueError("Finder snapshot must be a nonempty bounded array")
    scope = frozenset(eligible_oracle_ids)
    if any(not _ORACLE.fullmatch(oracle_id) for oracle_id in scope):
        raise ValueError("Finder scope requires exact canonical Oracle IDs")
    as_of: datetime | None = None
    resolved: dict[str, FinderEstimate | None] = {}
    conflicts: set[str] = set()
    for row in records:
        if not isinstance(row, dict):
            raise ValueError("Finder snapshot contains a non-object row")
        status = row.get("status")
        if status == "nicht_karte_oder_decktitel":
            if row.get("preisart") == _FINDER_PRICE or any(
                row.get(field) is not None for field in _NONCARD_PRICE_FIELDS
            ):
                raise ValueError("Finder non-card row contains card identity or price data")
            continue
        oracle_id = row.get("oracle_id")
        if (
            status not in ("karte", "karte_ohne_eur_trend")
            or row.get("quelle") != _FINDER_SOURCE
            or not isinstance(oracle_id, str)
            or not _ORACLE.fullmatch(oracle_id)
        ):
            raise ValueError("Finder snapshot has an unexpected source, schema or card identity")
        stamp = _timestamp(row.get("bulk_stand"))
        if as_of is not None and as_of != stamp:
            raise ValueError("Finder snapshot contains multiple source timestamps")
        as_of = stamp
        if oracle_id not in scope:
            continue
        estimate = _estimate(row)
        if oracle_id in resolved and resolved[oracle_id] != estimate:
            conflicts.add(oracle_id)
        resolved[oracle_id] = estimate
    if as_of is None:
        raise ValueError("Finder snapshot contains no card rows with a bulk timestamp")
    estimates = {
        oracle_id: estimate
        for oracle_id, estimate in resolved.items()
        if estimate is not None and oracle_id not in conflicts
    }
    return FinderPriceSnapshot(
        as_of, hashlib.sha256(data).hexdigest(), len(scope), MappingProxyType(estimates)
    )
