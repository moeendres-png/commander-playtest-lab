"""Read-only projection of imported TAM evidence into ordering inputs (#2254).

Binds observations by stored Oracle ID where present, otherwise by the exact
unique canonical name. Archidekt cohorts carry no stored canonical-attestation
flag, so they stay visible but never supply fallback credit. A missing
category-capped EDHREC row is unknown with the cohort's nominal denominator,
never zero.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict

from . import tam_evidence_order as order
from . import tam_finder_evidence as evidence
from .tam_import import OBSERVED_THEME_DATA_CLASS, TAM_COMMANDER_NAME

_GUIDE_KINDS: dict[str, order.GuideKind] = {
    "guide_recommendation": "recommended",
    "guide_conditional": "conditional",
    "guide_mention": "mention",
    "guide_recommended_cut": "recommended_cut",
}
_COHORTS = tuple(
    f"tam:{source}_bracket:{bracket}"
    for source in ("edhrec", "archidekt")
    for bracket in order.BRACKETS
)


def _nominal_totals(db: sqlite3.Connection) -> dict[str, int]:
    marks = ",".join("?" for _ in _COHORTS)
    totals: dict[str, int] = {}
    for cohort, total, count in db.execute(
        f"SELECT cohort, denominator, COUNT(*) FROM observation WHERE cohort IN ({marks}) "
        "AND metric = 'inclusion_pct' AND data_class = ? AND denominator > 0 "
        "GROUP BY cohort, denominator",
        (*_COHORTS, OBSERVED_THEME_DATA_CLASS),
    ):
        # Nominal cohort size is the most common row denominator.
        if (
            isinstance(cohort, str)
            and type(total) is int
            and (cohort not in totals or count > totals.get(f"{cohort}#count", 0))
        ):
            totals[cohort] = total
            totals[f"{cohort}#count"] = count
    return {key: value for key, value in totals.items() if not key.endswith("#count")}


def ordering_for(
    db: sqlite3.Connection, cards: dict[str, str]
) -> tuple[dict[str, order.Ordering], bool]:
    """Ordering per Oracle ID for {oracle_id: canonical name}; plus availability."""
    if not cards:
        return {}, False
    totals = _nominal_totals(db)
    available = bool(totals)
    cohorts: dict[str, list[order.CohortRow]] = defaultdict(list)
    guides: dict[str, list[order.GuideRelation]] = defaultdict(list)
    names = {name: oracle_id for oracle_id, name in cards.items()}
    marks = ",".join("?" for _ in _COHORTS)
    for cohort, card_name, n, total, snapshot, oracle_id in db.execute(
        f"SELECT o.cohort, o.card_name, o.numerator, o.denominator, o.snapshot, o.oracle_id "
        f"FROM observation o JOIN commander_binding b ON b.kind = 'observation_cohort' "
        f"AND b.key = o.cohort WHERE b.commander_name = ? AND o.cohort IN ({marks}) "
        "AND o.metric = 'inclusion_pct' AND o.data_class = ?",
        (TAM_COMMANDER_NAME, *_COHORTS, OBSERVED_THEME_DATA_CLASS),
    ):
        # A stored Oracle ID is authoritative: a foreign ID never falls back
        # to name binding. Only a missing ID may bind by exact canonical name.
        bound = (oracle_id if oracle_id in cards else None) if oracle_id else names.get(card_name)
        if bound is None or not isinstance(cohort, str):
            continue
        source: order.SourceKind = "edhrec" if ":edhrec_" in cohort else "archidekt"
        cohorts[bound].append(
            order.CohortRow(
                source=source,
                bracket=int(cohort.rsplit(":", 1)[1]),
                n=n if type(n) is int else None,
                total=total if type(total) is int else None,
                status="recorded"
                if type(n) is int and type(total) is int and 0 <= n <= total and total > 0
                else "unknown",
                attested=source == "edhrec",
                snapshot_date=evidence._date(snapshot),
                classification=evidence._cohort_classification(cohort),
            )
        )
    for metric, cohort, _card_name, url, oracle_id, bracket, role in db.execute(
        "SELECT o.metric, o.cohort, o.card_name, o.url, o.oracle_id, o.bracket_reported, o.role "
        "FROM observation o JOIN commander_binding b ON b.kind = 'observation_cohort' "
        "AND b.key = o.cohort WHERE b.commander_name = ? AND o.cohort GLOB 'tam:guide:*' "
        "AND o.data_class = ?",
        (TAM_COMMANDER_NAME, OBSERVED_THEME_DATA_CLASS),
    ):
        kind = _GUIDE_KINDS.get(metric)
        # Guide identity is Oracle-bound only; unresolved rows never bind by name.
        if kind is None or oracle_id not in cards or not isinstance(url, str) or not url:
            continue
        guides[oracle_id].append(
            order.GuideRelation(
                source=str(cohort).removeprefix("tam:guide:"),
                url=url,
                kind=kind,
                bracket_reported=bracket if isinstance(bracket, str) else None,
                role=role if isinstance(role, str) else None,
            )
        )
    result: dict[str, order.Ordering] = {}
    for oracle_id in cards:
        rows = list(cohorts.get(oracle_id, ()))
        present = {(row.source, row.bracket) for row in rows}
        for cohort, total in totals.items():
            nominal_source: order.SourceKind = "edhrec" if ":edhrec_" in cohort else "archidekt"
            bracket = int(cohort.rsplit(":", 1)[1])
            if (nominal_source, bracket) not in present:
                rows.append(
                    order.CohortRow(
                        source=nominal_source,
                        bracket=bracket,
                        n=None,
                        total=total,
                        status="unknown",
                        attested=nominal_source == "edhrec",
                        classification=evidence._cohort_classification(cohort),
                    )
                )
        result[oracle_id] = order.evaluate(tuple(rows), tuple(guides.get(oracle_id, ())))
    return result, available
