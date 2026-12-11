"""Optional TAM browsing order, not a tier, rating input, or strength estimate.

Inputs are pre-audited, rights-cleared cohorts of comparable TAM strategies chosen once
for the entire view. The caller resolves legal mainboards/Oracle identities, verifies
published bracket claims against the exact revision, and keeps private inventory out.
Existing Finder summaries (particularly those without per-list bracket provenance)
and guide "discussed" tags are deliberately not accepted as proof of recommendation.

This module never reads or persists source data. Neither cohort counts nor guide votes
are added. The supported bands are transparent finite-sample penalties, not calibrated
probabilities, independent trials, measures of power, or evidence of large-table play.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from re import compile
from typing import Literal

from .catalog import corpus_content_fingerprint
from .tam_import import TAM_COMMANDER_NAME

_BRACKETS = (3, 4, 5)
_ORACLE_ID = compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
_GUIDE_RELATIONS = ("recommended", "conditional", "discussed", "mention", "listed_in_example")
# Same minimum as the current counted-spread default, but independent of its score.
_MIN_DECKS = 30
# Require a lower support estimate of at least 2%; the higher boundaries reuse
# familiar share checkpoints without reusing the tier names.
_SUPPORT_PERCENT = (2, 10, 20, 35, 50)

GuideRelationship = Literal[
    "recommended", "conditional", "discussed", "mention", "listed_in_example"
]
CohortStatus = Literal[
    "no_verified_cohort",
    "ambiguous_cohort",
    "unverified_source",
    "card_conditioned",
    "incomplete",
    "no_eligible_decks",
    "available",
]
CardStatus = Literal[
    "unknown_card",
    "not_observed",
    "thin_sample",
    "single_appearance",
    "weak_support",
    "supported",
]


@dataclass(frozen=True)
class DeckObservation:
    commander_oracle_id: str
    mainboard: tuple[tuple[str, int], ...]
    # Only checked claims made by the source/author at this list revision belong here.
    # Unknown or inferred brackets are represented by an empty tuple.
    reported_brackets: tuple[int, ...]


@dataclass(frozen=True)
class CohortObservation:
    bracket: int
    cohort_id: str
    source_label: str
    snapshot_date: date
    coverage_complete: bool
    card_conditioned: bool
    decks: tuple[DeckObservation, ...]


@dataclass(frozen=True)
class GuideObservation:
    oracle_id: str
    source_id: str
    source_label: str
    author: str | None  # The source may have no verified byline.
    locator: str
    observed_on: date
    relationship: GuideRelationship


@dataclass(frozen=True)
class BracketEvidence:
    bracket: int
    cohort_id: str | None
    source_label: str | None
    snapshot_date: date | None
    n: int | None
    total: int | None
    # Canonical lists dropped for no direct bracket or contradictory claims.
    excluded_by_bracket: int
    status: CohortStatus | CardStatus
    support_band: int = 0


@dataclass(frozen=True)
class CardEvidence:
    brackets: tuple[BracketEvidence, ...]
    guide_notes: tuple[GuideObservation, ...]

    @property
    def order_key(self) -> tuple[int, int, int]:
        """Compare one strongest documented band; B4 and B5 tie at equal support."""
        strongest = max(
            (
                (row.support_band, 1 if row.bracket == 3 else 2)
                for row in self.brackets
                if row.support_band
            ),
            default=(0, 0),
        )
        return (*strongest, int(bool(self.positive_guide_notes)))

    @property
    def positive_guide_notes(self) -> tuple[GuideObservation, ...]:
        """Exactly the attributable citations eligible for the guide preference."""
        # Trim only citation-key boundaries; keep the attributed reports intact for display.
        citations = [
            ((note.source_id.strip(), note.locator.strip()), note) for note in self.guide_notes
        ]
        labels: dict[tuple[str, str], set[str]] = defaultdict(set)
        for key, note in citations:
            labels[key].add(note.relationship)
        return tuple(note for key, note in citations if labels[key] == {"recommended"})


@dataclass(frozen=True)
class _Sample:
    bracket: int
    status: CohortStatus
    metadata: tuple[str, str, date] | None = None
    excluded_by_bracket: int = 0
    total: int | None = None
    counts: Counter[str] | None = None

    def for_card(self, oracle_id: str, identified: bool) -> BracketEvidence:
        cohort_id, source, observed = self.metadata or (None, None, None)
        status: CohortStatus | CardStatus = self.status
        n, total, band = None, None, 0
        if not identified:
            status = "unknown_card"
        elif self.total is not None and self.counts is not None:
            n, total = self.counts[oracle_id], self.total
            status, band = _support(n, total)
        return BracketEvidence(
            self.bracket,
            cohort_id,
            source,
            observed,
            n,
            total,
            self.excluded_by_bracket,
            status,
            band,
        )


@dataclass(frozen=True)
class Projection:
    tam_oracle_id: str
    _known_cards: frozenset[str]
    _samples: tuple[_Sample, ...]
    _guides: dict[str, tuple[GuideObservation, ...]]

    def for_card(self, oracle_id: str) -> CardEvidence:
        identified = isinstance(oracle_id, str) and oracle_id in self._known_cards
        return CardEvidence(
            brackets=tuple(sample.for_card(oracle_id, identified) for sample in self._samples),
            guide_notes=self._guides.get(oracle_id, ()) if identified else (),
        )


def _oid(value: object) -> bool:
    return isinstance(value, str) and bool(_ORACLE_ID.fullmatch(value))


def _attribution(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 512


def _support(n: int, total: int) -> tuple[CardStatus, int]:
    if total < _MIN_DECKS:
        return "thin_sample", 0
    if not n:
        return "not_observed", 0
    if n == 1:
        return "single_appearance", 0
    # Exact integer check for Wilson's lower bound >= cut/100 (z = 1.96 = 49/25).
    # The first factor checks that the observed share is on or above the cut;
    # squaring without that check would also accept evidence far BELOW the cut.
    band = sum(
        delta**2 * 625 >= total * 2401 * cut * (100 - cut)
        for cut in _SUPPORT_PERCENT
        if (delta := 100 * n - cut * total) >= 0
    )
    return ("supported", band) if band else ("weak_support", 0)


def _board(
    deck: DeckObservation, tam_oracle_id: str
) -> tuple[str, frozenset[str], frozenset[int]] | None:
    if deck.commander_oracle_id != tam_oracle_id:
        return None
    if any(type(label) is not int or not 1 <= label <= 5 for label in deck.reported_brackets):
        return None
    main: Counter[str] = Counter()
    for card_id, quantity in deck.mainboard:
        if card_id == tam_oracle_id or not _oid(card_id) or type(quantity) is not int:
            return None
        if not 1 <= quantity <= 99:
            return None
        main[card_id] += quantity
    if main.total() != 99:
        return None
    rows = [(f"oid:{card_id}", "mainboard", quantity) for card_id, quantity in main.items()]
    rows.append((f"oid:{tam_oracle_id}", "commander", 1))
    return corpus_content_fingerprint(rows), frozenset(main), frozenset(deck.reported_brackets)


def _samples(cohorts: Sequence[CohortObservation], tam_oracle_id: str) -> tuple[_Sample, ...]:
    samples: dict[int, _Sample] = {}
    # Keep bracket claims for each physical list globally so a B4/B5 conflict
    # excludes that list from both samples even when published under other names.
    labels_by_deck: dict[str, set[int]] = defaultdict(set)
    deck_cards: dict[str, frozenset[str]] = {}
    observed: dict[int, set[str]] = {}
    matched: dict[int, set[str]] = {}
    for bracket in _BRACKETS:
        selected = [c for c in cohorts if type(c.bracket) is int and c.bracket == bracket]
        if len(selected) != 1:
            samples[bracket] = _Sample(
                bracket, "ambiguous_cohort" if selected else "no_verified_cohort"
            )
            continue
        (cohort,) = selected
        if (
            not _attribution(cohort.cohort_id)
            or not _attribution(cohort.source_label)
            or type(cohort.snapshot_date) is not date
        ):
            samples[bracket] = _Sample(bracket, "unverified_source")
            continue
        metadata = (cohort.cohort_id, cohort.source_label, cohort.snapshot_date)
        if cohort.card_conditioned is not False:
            samples[bracket] = _Sample(bracket, "card_conditioned", metadata)
            continue
        if cohort.coverage_complete is not True:
            samples[bracket] = _Sample(bracket, "incomplete", metadata)
            continue
        checked = [_board(deck, tam_oracle_id) for deck in cohort.decks]
        if None in checked:
            samples[bracket] = _Sample(bracket, "incomplete", metadata)
            continue
        # An independently bracket-tagged copy can corroborate/exclude a list,
        # but does not create membership in a snapshot where this label is absent.
        observed[bracket], matched[bracket] = set(), set()
        samples[bracket] = _Sample(bracket, "available", metadata)
        for row in checked:
            if row is None:  # Already rejected the whole incomplete cohort above.
                continue
            identity, cards, labels = row
            labels_by_deck[identity].update(labels)
            deck_cards[identity] = cards
            observed[bracket].add(identity)
            if bracket in labels:
                matched[bracket].add(identity)
    for bracket, fingerprints in observed.items():
        scoped = [key for key in matched[bracket] if labels_by_deck[key] == {bracket}]
        total = len(scoped)
        counts: Counter[str] = Counter(card for key in scoped for card in deck_cards[key])
        samples[bracket] = _Sample(
            bracket,
            "available" if total else "no_eligible_decks",
            samples[bracket].metadata,
            len(fingerprints) - total,
            total or None,
            counts if total else None,
        )
    return tuple(samples[bracket] for bracket in _BRACKETS)


def _guide_notes(
    notes: Iterable[GuideObservation], known: frozenset[str]
) -> dict[str, tuple[GuideObservation, ...]]:
    grouped: dict[str, set[GuideObservation]] = defaultdict(set)
    for note in notes:
        if (
            _oid(note.oracle_id)
            and note.oracle_id in known
            and note.relationship in _GUIDE_RELATIONS
            and type(note.observed_on) is date
            and (note.author is None or _attribution(note.author))
            and all(_attribution(v) for v in (note.source_id, note.source_label, note.locator))
        ):
            grouped[note.oracle_id].add(note)
    return {
        card: tuple(
            sorted(
                rows,
                key=lambda row: (
                    row.source_id,
                    row.locator,
                    row.observed_on,
                    row.relationship,
                    row.source_label,
                    row.author or "",
                ),
            )
        )
        for card, rows in grouped.items()
    }


def project(
    *,
    tam_oracle_id: str,
    known_card_ids: Iterable[str],
    cohorts: Sequence[CohortObservation],
    guide_notes: Iterable[GuideObservation] = (),
) -> Projection:
    """Build a view-wide projection from canonical source inputs; no alias fallback."""
    if not _oid(tam_oracle_id):
        raise ValueError("An exact TAM Commander Oracle ID is required")
    known = frozenset(card for card in known_card_ids if _oid(card) and card != tam_oracle_id)
    return Projection(
        tam_oracle_id, known, _samples(cohorts, tam_oracle_id), _guide_notes(guide_notes, known)
    )


def order_for_tam[T](
    rows: Sequence[T],
    *,
    commander_name: str,
    commander_oracle_id: str,
    oracle_id: Callable[[T], str],
    baseline_group: Callable[[T], Hashable],
    evidence: Projection,
    enabled: bool = False,
) -> list[T]:
    """Stable, opt-in order within each existing usage tier/role bucket only."""
    result = list(rows)
    if (
        not enabled
        or commander_name != TAM_COMMANDER_NAME
        or commander_oracle_id != evidence.tam_oracle_id
    ):
        return result
    groups = [baseline_group(row) for row in result]
    buckets: dict[Hashable, list[T]] = defaultdict(list)
    for group, row in zip(groups, result, strict=True):
        buckets[group].append(row)
    ordered = {
        group: iter(
            sorted(
                bucket, key=lambda row: evidence.for_card(oracle_id(row)).order_key, reverse=True
            )
        )
        for group, bucket in buckets.items()
    }
    return [next(ordered[group]) for group in groups]
