"""Opt-in strategy discovery from one independently reviewed local aggregate.

Not an importer, public API, recommendation or default Finder gate. The caller
must authorize the current deck, source and snapshot *before* this call. Pins
come from a trusted review registry, never the request or the supplied bytes.
Never promote tag-only matches, duplicate lists or unresolved primary combo plans
to a reviewed cohort. No deck rows, external lookups, prices or inferred zeroes.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from uuid import UUID

CHULANE = "ebf7ce9b-9e5e-4557-9e28-76556997f0ee"
TAM = "c92c7744-0c92-4a36-9ada-4ffca812009e"
_PLANS = {CHULANE: {"ramp", "landfall", "card_advantage"}, TAM: {"planeswalkers"}}
_SCHEMA = "cpl.strategy.reviewed.v1"
_MAX_BYTES = 2_000_000


@dataclass(frozen=True)
class Scope:
    commander: str
    source: str
    bracket: int
    plan: str
    snapshot: str
    source_sha256: str
    denominator: int


@dataclass(frozen=True)
class LocalCard:
    """From the authorized current Finder snapshot, not from aggregate bytes."""

    oracle_id: str
    name: str
    paper: bool
    commander_legal: bool
    supported_front: bool
    color_identity: frozenset[str]


@dataclass(frozen=True)
class Observation:
    oracle_id: str
    name: str
    hits: int


class Coverage(StrEnum):
    UNKNOWN = "no_reviewed_cohort"
    THIN = "thin_cohort_hidden"
    ELIGIBLE = "eligible_not_loaded"
    PARTIAL = "positive_hits_only_omissions_unknown"


@dataclass(frozen=True)
class Projection:
    scope: Scope
    observations: tuple[Observation, ...]
    unmatched: int
    coverage: Coverage = Coverage.PARTIAL


def _require(ok: bool) -> None:
    if not ok:
        raise ValueError("Invalid reviewed strategy aggregate")


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _scope(scope: Scope, today: date) -> None:
    _require(type(scope.commander) is str and scope.commander in _PLANS)
    _require(type(scope.plan) is str and scope.plan in _PLANS[scope.commander])
    _require(type(scope.source) is str and scope.source in ("edhrec", "archidekt"))
    _require(type(scope.bracket) is int and scope.bracket in (4, 5))
    _require(type(scope.denominator) is int and 0 <= scope.denominator <= 1_000_000)
    _require(type(scope.snapshot) is str and type(today) is date)
    day = date.fromisoformat(scope.snapshot)
    _require(day.isoformat() == scope.snapshot and day <= today)
    _require(
        type(scope.source_sha256) is str
        and re.fullmatch("[0-9a-f]{64}", scope.source_sha256) is not None
    )


def coverage_for_scope(scope: Scope | None, *, today: date) -> Coverage:
    """Trusted registry metadata only, never per-card membership in thin groups.

    These states apply only to the evidence overlay. None removes a legal
    card from the independent local catalog. Missing and singleton hits remain
    unknown, never evidence of non-use. Even a loaded result is partial.
    """
    if scope is None:
        return Coverage.UNKNOWN
    _scope(scope, today)
    return Coverage.THIN if scope.denominator < 20 else Coverage.ELIGIBLE


def project(
    raw: bytes,
    *,
    expected: Scope,
    approved_sha256: str,
    today: date,
    resolve: Callable[[str], LocalCard | None],
) -> Projection:
    """Project exact eligible parent IDs only. Unmatched is not a negative hit.

    The reviewed producer must suppress small cohorts and singletons *before*
    packaging. Reject unsafe packages whole, even if a pin was provisioned.
    """
    _require(coverage_for_scope(expected, today=today) == Coverage.ELIGIBLE)
    _require(
        type(raw) is bytes
        and 0 < len(raw) <= _MAX_BYTES
        and hashlib.sha256(raw).hexdigest() == approved_sha256
    )
    try:
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except RecursionError as exc:
        raise ValueError("Nested aggregate") from exc
    meta = {
        "schema": _SCHEMA,
        "commander": expected.commander,
        "source": expected.source,
        "bracket": expected.bracket,
        "plan": expected.plan,
        "snapshot": expected.snapshot,
        "source_sha256": expected.source_sha256,
        "denominator": expected.denominator,
    }
    _require(isinstance(payload, dict) and set(payload) == set(meta) | {"hits"})
    _require(all(type(payload[k]) is type(v) and payload[k] == v for k, v in meta.items()))
    hits = payload["hits"]
    _require(
        isinstance(hits, dict) and 0 < len(hits) <= min(20_000, 99 * expected.denominator // 2)
    )
    for oid, n in hits.items():
        identity = UUID(oid)
        _require(str(identity) == oid and identity.version == 4 and oid != expected.commander)
        _require(type(n) is int and 2 <= n <= expected.denominator)
    _require(sum(hits.values()) <= 99 * expected.denominator)
    allowed = frozenset("WUG" if expected.commander == CHULANE else "WUBRG")
    visible = []
    for oid, n in sorted(hits.items()):
        card = resolve(oid)
        if card is None:
            continue
        _require(
            card.oracle_id == oid
            and type(card.name) is str
            and 0 < len(card.name) <= 256
            and card.name == card.name.strip()
            and card.name.isprintable()
        )
        _require(
            card.paper is True and card.commander_legal is True and card.supported_front is True
        )
        _require(isinstance(card.color_identity, frozenset) and card.color_identity <= allowed)
        visible.append(Observation(oid, card.name, n))
    visible.sort(key=lambda c: (c.name.casefold(), c.oracle_id))
    return Projection(expected, tuple(visible), len(hits) - len(visible))
