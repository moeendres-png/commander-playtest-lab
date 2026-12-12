"""Pure TAM evidence-ordering policy (#2254).

Documented deck usage plus explicit guide recommendations order the Finder;
the internal key is never a card-strength score and is never persisted.
Cohorts stay separate: per bracket one source is selected (a recorded
EDHREC row first, a completely attested Archidekt row only as fallback),
contributions are never summed across brackets or sources, and unknown
evidence is never treated as zero.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

POLICY_VERSION = "tam-evidence-order-1"
WEIGHTS: dict[int, Fraction] = {3: Fraction(1), 4: Fraction(3, 2), 5: Fraction(2)}
MIN_COHORT = 20
MIN_OCCURRENCES = 2
SHRINKAGE = 20
GUIDE_CAP = Fraction(1, 4)
BRACKETS = (3, 4, 5)

SourceKind = Literal["edhrec", "archidekt"]
ORDERED_COHORTS = tuple(
    f"tam:{source}_bracket:{bracket}" for source in ("edhrec", "archidekt") for bracket in BRACKETS
)
Status = Literal["recorded", "unknown", "lower_bound", "unavailable", "conflict"]
GuideKind = Literal["recommended", "conditional", "mention", "recommended_cut"]
Reason = Literal[
    "eligible",
    "thin_cohort",
    "singleton",
    "recorded_zero",
    "unknown",
    "lower_bound",
    "unavailable",
    "malformed",
    "unattested",
    "conflict",
]


@dataclass(frozen=True, slots=True)
class CohortRow:
    """One bracket cohort observation for one card from one source."""

    source: SourceKind
    bracket: int
    n: int | None
    total: int | None
    status: Status = "recorded"
    attested: bool = True
    snapshot_date: str | None = None
    classification: str = ""
    source_ref: str | None = None
    nominal_rows: int | None = None


@dataclass(frozen=True, slots=True)
class GuideRelation:
    """One attributed guide relation; a guide is one voice, never n/N."""

    source: str
    url: str
    kind: GuideKind
    bracket_reported: str | None = None
    role: str | None = None
    condition: str | None = None
    retrieved_at: str | None = None
    source_ref: str | None = None


@dataclass(frozen=True, slots=True)
class BracketResult:
    bracket: int
    selected: CohortRow | None
    alternatives: tuple[CohortRow, ...]
    eligible: bool
    reason: Reason
    contribution: Fraction


@dataclass(frozen=True, slots=True)
class Ordering:
    policy_version: str
    key: Fraction
    bracket_component: Fraction
    guide_component: Fraction
    winning_bracket: int | None
    winning_source: SourceKind | None
    guide_recommended: bool
    guide_conflict: bool
    brackets: tuple[BracketResult, ...]
    guide_relations: tuple[GuideRelation, ...] = ()


def _valid(row: CohortRow) -> bool:
    return (
        row.bracket in WEIGHTS
        and type(row.n) is int
        and type(row.total) is int
        and row.total > 0
        and 0 <= row.n <= row.total
    )


def _source_row(rows: tuple[CohortRow, ...], source: SourceKind) -> CohortRow | None:
    matching = tuple(row for row in rows if row.source == source)
    if not matching:
        return None
    if len(matching) == 1:
        return matching[0]
    # Exact duplicates were already deduplicated by the caller. Conflicting
    # rows for one source/cohort are malformed evidence: never pick one by
    # input order, never let the conflict supply ordering credit, and never
    # attest one arbitrary row's snapshot, attestation or classification.
    # The conflicting rows themselves stay visible as alternatives.
    return CohortRow(
        source=source,
        bracket=matching[0].bracket,
        n=None,
        total=None,
        status="conflict",
        attested=False,
        snapshot_date=None,
        classification="conflicting rows for one source/cohort; "
        "snapshot and attestation unverified",
    )


def _select(rows: tuple[CohortRow, ...], bracket: int) -> BracketResult:
    in_bracket = tuple(dict.fromkeys(row for row in rows if row.bracket == bracket))
    edhrec = _source_row(in_bracket, "edhrec")
    archidekt = _source_row(in_bracket, "archidekt")
    # A recorded EDHREC row is selected even when thin, singleton or zero;
    # fallback only when it is missing, unknown or malformed.
    selected: CohortRow | None = None
    if edhrec is not None and edhrec.status == "recorded" and _valid(edhrec):
        selected = edhrec
    elif edhrec is not None and edhrec.status == "conflict":
        # Conflicting EDHREC rows quarantine the bracket; an Archidekt
        # fallback must not bypass the conflict and supply credit anyway.
        selected = edhrec
    elif archidekt is not None:
        selected = archidekt
    elif edhrec is not None:
        selected = edhrec
    alternatives = tuple(row for row in in_bracket if row is not selected)
    if selected is None:
        return BracketResult(bracket, None, alternatives, False, "unknown", Fraction(0))
    if selected.status != "recorded":
        reason: Reason = selected.status
        return BracketResult(bracket, selected, alternatives, False, reason, Fraction(0))
    if not _valid(selected) or selected.n is None or selected.total is None:
        return BracketResult(bracket, selected, alternatives, False, "malformed", Fraction(0))
    if not selected.attested:
        return BracketResult(bracket, selected, alternatives, False, "unattested", Fraction(0))
    if selected.total < MIN_COHORT:
        return BracketResult(bracket, selected, alternatives, False, "thin_cohort", Fraction(0))
    if selected.n == 0:
        return BracketResult(bracket, selected, alternatives, False, "recorded_zero", Fraction(0))
    if selected.n < MIN_OCCURRENCES:
        return BracketResult(bracket, selected, alternatives, False, "singleton", Fraction(0))
    contribution = WEIGHTS[bracket] * Fraction(selected.n - 1, selected.total + SHRINKAGE)
    return BracketResult(bracket, selected, alternatives, True, "eligible", contribution)


def guide_component(relations: tuple[GuideRelation, ...]) -> tuple[Fraction, bool, bool]:
    """Capped guide bonus; a citation with mixed labels never promotes."""
    by_citation: dict[tuple[str, str], set[GuideKind]] = {}
    for relation in relations:
        by_citation.setdefault((relation.source, relation.url), set()).add(relation.kind)
    recommended = any(kinds == {"recommended"} for kinds in by_citation.values())
    conflict = any("recommended" in kinds and len(kinds) > 1 for kinds in by_citation.values())
    return (GUIDE_CAP if recommended else Fraction(0)), recommended, conflict


def evaluate(cohorts: tuple[CohortRow, ...], guides: tuple[GuideRelation, ...]) -> Ordering:
    brackets = tuple(_select(cohorts, bracket) for bracket in BRACKETS)
    component = max((result.contribution for result in brackets), default=Fraction(0))
    guide, recommended, conflict = guide_component(guides)
    winner = next(
        (result for result in brackets if component > 0 and result.contribution == component),
        None,
    )
    return Ordering(
        policy_version=POLICY_VERSION,
        key=component + guide,
        bracket_component=component,
        guide_component=guide,
        winning_bracket=winner.bracket if winner else None,
        winning_source=winner.selected.source if winner and winner.selected else None,
        guide_recommended=recommended,
        guide_conflict=conflict,
        brackets=brackets,
        guide_relations=tuple(dict.fromkeys(guides)),
    )
