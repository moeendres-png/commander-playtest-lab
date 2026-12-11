"""Read-only projection of imported TAM evidence into ordering inputs (#2254).

Identity is fail-closed: a stored Oracle ID binds only when the stored card
name agrees with that ID's canonical name (in the candidate set and, where a
catalog table exists, in the whole catalog); a name without a stored ID binds
only when it is globally unique in the catalog and cannot denote another
card's face. An explicitly unassigned identity ("") never binds by name.
Archidekt cohorts carry no stored canonical-attestation flag, so they stay
visible but never supply fallback credit. A missing category-capped EDHREC
row is unknown with the cohort's nominal denominator, never zero; the
nominal denominator comes only from commander-bound rows of one snapshot
with an unambiguous modal denominator — conflicting snapshots or tied
denominators quarantine the cohort instead of being resolved by guesswork.
"""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict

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
# Cohort rows count only when bound to exactly this commander.
_BOUND = (
    "JOIN commander_binding b ON b.kind = 'observation_cohort' AND b.key = o.cohort "
    "WHERE b.commander_name = ? "
    "AND NOT EXISTS (SELECT 1 FROM commander_binding other WHERE other.kind = b.kind "
    "AND other.key = b.key AND other.commander_name != b.commander_name) "
)


def _table_exists(db: sqlite3.Connection, table: str) -> bool:
    return (
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
        ).fetchone()
        is not None
    )


def _column_exists(db: sqlite3.Connection, table: str, column: str) -> bool:
    return any(row[1] == column for row in db.execute(f"PRAGMA table_info({table})"))


class _Identity:
    """Canonical name/ID agreement against candidates and the whole catalog."""

    def __init__(self, db: sqlite3.Connection, cards: dict[str, str]) -> None:
        self.cards = cards
        by_name: dict[str, set[str]] = defaultdict(set)
        for oracle_id, name in cards.items():
            by_name[name].add(oracle_id)
        self.unique_names = {
            name: next(iter(ids)) for name, ids in by_name.items() if len(ids) == 1
        }
        self.catalog = _table_exists(db, "scryfall_card")
        self.catalog_name: dict[str, str] = {}
        self.catalog_ids: dict[str, set[str]] = defaultdict(set)
        self.face_ambiguous: set[str] = set()
        if not self.catalog or not cards:
            return
        ids = tuple(cards)
        names = tuple(by_name)
        id_marks = ",".join("?" for _ in ids)
        name_marks = ",".join("?" for _ in names)
        for oracle_id, name in db.execute(
            f"SELECT oracle_id, name FROM scryfall_card "
            f"WHERE oracle_id IN ({id_marks}) OR name IN ({name_marks})",
            (*ids, *names),
        ):
            if isinstance(oracle_id, str) and isinstance(name, str):
                self.catalog_name[oracle_id] = name
                self.catalog_ids[name].add(oracle_id)
        if _column_exists(db, "scryfall_card", "front_name"):
            for (front,) in db.execute(
                f"SELECT DISTINCT front_name FROM scryfall_card "
                f"WHERE front_name IN ({name_marks}) AND name NOT IN ({name_marks})",
                (*names, *names),
            ):
                if isinstance(front, str):
                    self.face_ambiguous.add(front)
        for (name,) in db.execute(
            "SELECT DISTINCT name FROM scryfall_card WHERE instr(name, ' // ') > 0"
        ):
            if isinstance(name, str):
                for face in name.split(" // "):
                    if face in by_name and face != name:
                        self.face_ambiguous.add(face)

    def bind(self, card_name: object, oracle_id: object) -> str | None:
        """Candidate Oracle ID for one stored row, or None when unproven."""
        if oracle_id is not None:
            # "" is explicitly unassigned; a stored ID must agree with the
            # stored name, in the candidate set and in the whole catalog.
            if not isinstance(oracle_id, str) or not oracle_id:
                return None
            bound = oracle_id.lower()
            if bound not in self.cards or self.cards[bound] != card_name:
                return None
            if self.catalog and self.catalog_name.get(bound) != card_name:
                return None
            return bound
        if not isinstance(card_name, str):
            return None
        named = self.unique_names.get(card_name)
        if named is None or card_name in self.face_ambiguous:
            return None
        if self.catalog and self.catalog_ids.get(card_name) != {named}:
            return None
        return named


def _cohort_state(
    db: sqlite3.Connection,
) -> tuple[dict[str, tuple[int, str | None]], set[str]]:
    """Nominal (denominator, snapshot) per cohort, plus conflicted cohorts.

    Only commander-bound rows count. A cohort with more than one snapshot
    (or source, where recorded) or with tied modal denominators has no
    nominal denominator and is quarantined as conflicted.
    """
    marks = ",".join("?" for _ in _COHORTS)
    source_expr = "o.source_id" if _column_exists(db, "observation", "source_id") else "NULL"
    denominators: dict[str, Counter[int]] = defaultdict(Counter)
    snapshots: dict[str, set[object]] = defaultdict(set)
    sources: dict[str, set[object]] = defaultdict(set)
    for cohort, total, snapshot, source_id, count in db.execute(
        f"SELECT o.cohort, o.denominator, o.snapshot, {source_expr}, COUNT(*) "
        f"FROM observation o {_BOUND}"
        f"AND o.cohort IN ({marks}) AND o.metric = 'inclusion_pct' "
        "AND o.data_class = ? AND o.denominator > 0 "
        "GROUP BY o.cohort, o.denominator, o.snapshot, "
        f"{source_expr}",
        (TAM_COMMANDER_NAME, *_COHORTS, OBSERVED_THEME_DATA_CLASS),
    ):
        if not isinstance(cohort, str) or type(total) is not int:
            continue
        denominators[cohort][total] += count
        snapshots[cohort].add(snapshot)
        if source_id is not None:
            sources[cohort].add(source_id)
    nominal: dict[str, tuple[int, str | None]] = {}
    conflicted: set[str] = set()
    for cohort, counter in denominators.items():
        ranked = counter.most_common()
        tied = len(ranked) > 1 and ranked[0][1] == ranked[1][1]
        if tied or len(snapshots[cohort]) > 1 or len(sources[cohort]) > 1:
            conflicted.add(cohort)
            continue
        snapshot = next(iter(snapshots[cohort]))
        nominal[cohort] = (ranked[0][0], evidence._date(snapshot))
    return nominal, conflicted


def ordering_for(
    db: sqlite3.Connection, cards: dict[str, str]
) -> tuple[dict[str, order.Ordering], bool]:
    """Ordering per Oracle ID for {oracle_id: canonical name}; plus availability.

    Availability comes from admissible evidence only: a nominal cohort, a
    bound cohort row, or a bound guide relation. Guide-only evidence is
    available; rows that fail identity binding never declare availability.
    """
    if not cards:
        return {}, False
    identity = _Identity(db, cards)
    nominal, conflicted = _cohort_state(db)
    cohorts: dict[str, list[order.CohortRow]] = defaultdict(list)
    guides: dict[str, list[order.GuideRelation]] = defaultdict(list)
    marks = ",".join("?" for _ in _COHORTS)
    for cohort, card_name, n, total, snapshot, oracle_id in db.execute(
        "SELECT o.cohort, o.card_name, o.numerator, o.denominator, o.snapshot, o.oracle_id "
        f"FROM observation o {_BOUND}"
        f"AND o.cohort IN ({marks}) AND o.metric = 'inclusion_pct' AND o.data_class = ?",
        (TAM_COMMANDER_NAME, *_COHORTS, OBSERVED_THEME_DATA_CLASS),
    ):
        bound = identity.bind(card_name, oracle_id)
        if bound is None or not isinstance(cohort, str):
            continue
        source: order.SourceKind = "edhrec" if ":edhrec_" in cohort else "archidekt"
        valid = type(n) is int and type(total) is int and 0 <= n <= total and total > 0
        classification = evidence._cohort_classification(cohort)
        if cohort in conflicted:
            classification += "; conflicting cohort snapshots/denominators, quarantined"
        cohorts[bound].append(
            order.CohortRow(
                source=source,
                bracket=int(cohort.rsplit(":", 1)[1]),
                n=n if type(n) is int else None,
                total=total if type(total) is int else None,
                status="conflict" if cohort in conflicted else "recorded" if valid else "unknown",
                attested=source == "edhrec" and cohort not in conflicted,
                snapshot_date=evidence._date(snapshot),
                classification=classification,
            )
        )
    for metric, cohort, card_name, url, oracle_id, bracket, role in db.execute(
        "SELECT o.metric, o.cohort, o.card_name, o.url, o.oracle_id, o.bracket_reported, o.role "
        f"FROM observation o {_BOUND}"
        "AND o.cohort GLOB 'tam:guide:*' AND o.data_class = ?",
        (TAM_COMMANDER_NAME, OBSERVED_THEME_DATA_CLASS),
    ):
        kind = _GUIDE_KINDS.get(metric)
        # Guide identity is Oracle-bound only; a missing ID never binds by name.
        bound = identity.bind(card_name, oracle_id) if oracle_id is not None else None
        if kind is None or bound is None or not isinstance(url, str) or not url:
            continue
        guides[bound].append(
            order.GuideRelation(
                source=str(cohort).removeprefix("tam:guide:"),
                url=url,
                kind=kind,
                bracket_reported=bracket if isinstance(bracket, str) else None,
                role=role if isinstance(role, str) else None,
            )
        )
    available = bool(nominal or cohorts or guides)
    result: dict[str, order.Ordering] = {}
    for oracle_id in cards:
        rows = list(cohorts.get(oracle_id, ()))
        present = {(row.source, row.bracket) for row in rows}
        for cohort, (total, snapshot_date) in nominal.items():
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
                        snapshot_date=snapshot_date,
                        classification=evidence._cohort_classification(cohort),
                    )
                )
        for cohort in conflicted:
            conflict_source: order.SourceKind = "edhrec" if ":edhrec_" in cohort else "archidekt"
            bracket = int(cohort.rsplit(":", 1)[1])
            if (conflict_source, bracket) not in present:
                rows.append(
                    order.CohortRow(
                        source=conflict_source,
                        bracket=bracket,
                        n=None,
                        total=None,
                        status="conflict",
                        attested=False,
                        snapshot_date=None,
                        classification=evidence._cohort_classification(cohort)
                        + "; conflicting cohort snapshots/denominators, quarantined",
                    )
                )
        result[oracle_id] = order.evaluate(tuple(rows), tuple(guides.get(oracle_id, ())))
    return result, available
