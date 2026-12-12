"""Explicitly reviewed same-job pairs for the selected TAM Finder card (#2239).

The caller resolves exact eligible Oracle IDs, ownership and current draft membership in
one authorized local Finder read. Shared broad role tags, usage and guide credits do not
establish interchangeability. This module does not read files, prices, state or the network.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

BudgetJob = Literal["tapped_basic_fetch_land", "typed_forest_ramp"]
Ownership = Literal["owned", "not_owned", "unknown"]


@dataclass(frozen=True, slots=True)
class ScopedFinderMember:
    """An eligible exact-ID row projected under the current Finder authority."""

    oracle_id: str
    ownership: Ownership
    in_draft: bool | None


class OneSnapshotComparison(Protocol):
    """Ordering from a single validated nonfoil snapshot, not two displayed prices."""

    def lower_nonfoil_estimate(
        self, reference_id: str, alternative_id: str, *, now: datetime
    ) -> bool: ...


@dataclass(frozen=True, slots=True)
class Alternative:
    oracle_id: str
    in_draft: bool | None


@dataclass(frozen=True, slots=True)
class BudgetAlternatives:
    job: BudgetJob
    owned: Alternative | None = None
    cheaper: Alternative | None = None


# Exact Oracle identities, not localized names or loose tags. These pairs do not
# grant guide credit. Evidence: GameTyrant budget mana for the tap+sac basic lands;
# Shielded Lotus early-game prose and Oracle text for the 1G Forest-subtype sorceries.
# For the latter, the fetched land's own entry effects still apply.
_WILDS = "a75445d3-1303-4bb5-89ad-26ea93fecd48"
_EXPANSE = "1bd3e453-aa21-4ee6-95c2-d6d920ee8e7a"
_LORE = "78826359-fe63-44ad-adc4-a17ffcd710e4"
_VISITS = "1b882a0e-0ede-4d1a-bd1a-9b7cffbcde8e"
_PAIR: dict[str, tuple[BudgetJob, str]] = {
    _WILDS: ("tapped_basic_fetch_land", _EXPANSE),
    _EXPANSE: ("tapped_basic_fetch_land", _WILDS),
    _LORE: ("typed_forest_ramp", _VISITS),
    _VISITS: ("typed_forest_ramp", _LORE),
}


def candidate_id(reference_id: str) -> str | None:
    """The one mechanically comparable peer to re-authorize; grants no access itself."""
    pair = _PAIR.get(reference_id)
    return pair[1] if pair is not None else None


def alternatives(
    reference_id: str,
    *,
    members: Mapping[str, ScopedFinderMember],
    comparison: OneSnapshotComparison | None,
    now: datetime,
) -> BudgetAlternatives | None:
    """Return one distinct peer if the current read supports its asserted status.

    Membership in `members` must come from the selected card's current authorized
    catalog/scope, not browser-supplied IDs. Only the price owner binds the comparison
    to one parsed, dated, verified local snapshot for those IDs. A native Cardmarket
    display with an unspecified finish is not a comparable snapshot. A result with
    no peer merely means no owned or cheaper alternative is established.
    """
    pair = _PAIR.get(reference_id)
    if pair is None:
        return None
    job, other_id = pair
    reference = members.get(reference_id)
    peer = members.get(other_id)
    if (
        reference is None
        or reference.oracle_id != reference_id
        or peer is None
        or peer.oracle_id != other_id
    ):
        return None
    if peer.ownership == "owned":
        return BudgetAlternatives(job, owned=Alternative(other_id, peer.in_draft))
    # Do not suggest purchasing a card already in the current draft or where draft
    # coverage is unknown. An owned peer can still be shown as already included.
    if (
        reference.ownership == peer.ownership == "not_owned"
        and peer.in_draft is False
        and comparison is not None
        and now.tzinfo is not None
        and now.utcoffset() is not None
        and comparison.lower_nonfoil_estimate(reference_id, other_id, now=now)
    ):
        return BudgetAlternatives(job, cheaper=Alternative(other_id, False))
    return BudgetAlternatives(job)
