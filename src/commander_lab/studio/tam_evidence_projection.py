"""Read-only projection of imported TAM evidence into ordering inputs (#2254).

Identity is fail-closed: a stored Oracle ID binds only when the stored card
name agrees with that ID's canonical name (in the candidate set and, where a
catalog table exists, in the whole catalog, with no contradictory local card
link); a name without a stored ID binds only when it is globally unique in
the catalog and cannot denote another card's face. An explicitly unassigned
identity ("") never binds by name, and guide relations bind by Oracle ID
only. Rows are admissible only for a frozen public source with the expected
title, digest, snapshot and source class. A linked
collection card that contradicts the stored identity rejects the row.
Archidekt cohorts carry no stored canonical-attestation flag, so they stay
visible but never supply fallback credit. A missing category-capped EDHREC
row is unknown with the cohort's nominal denominator, never zero; the
nominal denominator is the modal denominator of distinct, commander-bound,
identity-consistent rows of one snapshot and one source, labelled as such —
conflicting snapshots/sources or tied modal denominators quarantine the
cohort instead of being resolved by guesswork. Availability comes only from
admissible evidence: guide-only evidence is available, while invalid or
unbound rows never declare it.
"""

from __future__ import annotations

import re
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, replace

from . import tam_evidence_order as order
from . import tam_finder_evidence as evidence
from .store import DataClass
from .tam_import import OBSERVED_THEME_DATA_CLASS, TAM_COMMANDER_NAME

_GUIDE_KINDS: dict[str, order.GuideKind] = {
    "guide_recommendation": "recommended",
    "guide_conditional": "conditional",
    "guide_mention": "mention",
    "guide_recommended_cut": "recommended_cut",
}


@dataclass(frozen=True, slots=True)
class _Source:
    title: str
    digest: str
    day: str

    def snapshot_ref(self, fields: tuple[object, ...]) -> str | None:
        source_id, digest, title, source_class, snapshot = fields
        if (digest, title, source_class, snapshot) != (
            self.digest,
            self.title,
            DataClass.ORIGINAL_SOURCE.value,
            self.day,
        ):
            return None
        return evidence._snapshot_ref(source_id, digest)


# Only the reviewed public Git snapshots in data/research/tam_evidence_20261211
# may supply ordering evidence. Bind exact imported bytes, not a familiar
# filename or a self-consistent digest belonging to some other Studio source.
_EDHREC_SOURCES = {
    3: _Source(
        "tam_bracket_signals_b3.json",
        "083fe1a6ca92b023ccf3698aebc5ebae2e468b5954284e0fa9abe52ea6aa6984",
        "2026-11-17",
    ),
    4: _Source(
        "tam_bracket_signals_b4.json",
        "50b56432d11c5ffcedd9d1a3887d01c5dfa7cd2c80f1e87c4cab9b4210ec6a32",
        "2026-11-17",
    ),
    5: _Source(
        "tam_bracket_signals_b5.json",
        "2936ed1ea01977005394f9db362d6803d1dba4cecc9995a5e0cad4acd383a25f",
        "2026-11-17",
    ),
}
_ARCHIDEKT_SOURCE = _Source(
    "tam_archidekt_decks",
    "e90a4acdb7a7ab7c1280e9f1bbba9c308bc14924072858d496af373abceadd25",
    "2026-12-11",
)
_COHORT_SOURCES = {
    **{f"tam:edhrec_bracket:{bracket}": _EDHREC_SOURCES[bracket] for bracket in order.BRACKETS},
    **{f"tam:archidekt_bracket:{bracket}": _ARCHIDEKT_SOURCE for bracket in order.BRACKETS},
}
_GUIDE_PACKS = {
    1: _Source(
        "tam_guide_evidence_1.json",
        "20517b6c0059ecf0c797bd9d1b2d242e1d59da011dfaf60875565ad7b9ab9215",
        "2026-12-11",
    ),
    2: _Source(
        "tam_guide_evidence_2.json",
        "193e6d340a0e2016bed4066aaeb658bab34ad318d9f8a67130cc50d4e2e8b366",
        "2026-12-11",
    ),
}
_GUIDE_CITATIONS = {
    "gametyrant": (
        (1,),
        "https://gametyrant.com/news/how-to-build-a-tam-the-possibility-commander-deck",
    ),
    "shielded_lotus": (
        (1,),
        "https://shielded-lotus.com/blogs/news/tam-the-possibility-commander-guide-deep-dive",
    ),
    "draftsim": ((1,), "https://draftsim.com/tam-the-possibility-edh-deck/"),
    "nerd_leagues": ((1, 2), "https://www.nerdleagues.com/blog/tam-the-possibility-edh-deck-guide"),
    "foiltilt": ((2,), "https://decks.foiltilt.com/treaty-violation/"),
    "possibility_engine": ((2,), "https://archidekt.com/decks/26579498/tam_the_possibility_engine"),
    "deckcortex": ((2,), "https://deckcortex.com/articles/tam-the-possibility-commander-guide"),
}

# Cohort rows count only when bound to exactly this commander. EXISTS (not a
# JOIN) so duplicate binding rows can never multiply an observation.
_BOUND = (
    "WHERE EXISTS (SELECT 1 FROM commander_binding b WHERE b.kind = 'observation_cohort' "
    "AND b.key = o.cohort AND b.commander_name = ?) "
    "AND NOT EXISTS (SELECT 1 FROM commander_binding other "
    "WHERE other.kind = 'observation_cohort' AND other.key = o.cohort "
    "AND other.commander_name != ?) "
)
_ORACLE_ID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")


def _table_exists(db: sqlite3.Connection, table: str) -> bool:
    return (
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
        ).fetchone()
        is not None
    )


def _column_exists(db: sqlite3.Connection, table: str, column: str) -> bool:
    return any(row[1] == column for row in db.execute(f"PRAGMA table_info({table})"))


def _chunks(values: tuple[str, ...]) -> list[tuple[str, ...]]:
    return [values[start : start + 400] for start in range(0, len(values), 400)]


class _Identity:
    """Canonical name/ID agreement against candidates and the whole catalog."""

    def __init__(
        self,
        db: sqlite3.Connection,
        cards: dict[str, str],
        row_names: set[str],
        row_ids: set[str],
    ) -> None:
        self.cards = cards
        by_name: dict[str, set[str]] = defaultdict(set)
        for oracle_id, name in cards.items():
            by_name[name].add(oracle_id)
        self.unique_names = {
            name: next(iter(ids)) for name, ids in by_name.items() if len(ids) == 1
        }
        names = tuple(sorted(set(by_name) | row_names))
        ids = tuple(sorted(set(cards) | row_ids))
        self.catalog = _table_exists(db, "scryfall_card")
        self.catalog_name: dict[str, str] = {}
        self.catalog_conflict: set[str] = set()
        self.catalog_ids: dict[str, set[str]] = defaultdict(set)
        self.face_ambiguous: set[str] = set()
        if self.catalog and (ids or names):
            for chunk in _chunks(ids):
                marks = ",".join("?" for _ in chunk)
                for oracle_id, name in db.execute(
                    f"SELECT oracle_id, name FROM scryfall_card WHERE oracle_id IN ({marks})",
                    chunk,
                ):
                    if isinstance(oracle_id, str) and isinstance(name, str):
                        key = oracle_id.lower()
                        if key in self.catalog_name and self.catalog_name[key] != name:
                            self.catalog_conflict.add(key)
                        self.catalog_name[key] = name
                        self.catalog_ids[name].add(key)
            for chunk in _chunks(names):
                marks = ",".join("?" for _ in chunk)
                for oracle_id, name in db.execute(
                    f"SELECT oracle_id, name FROM scryfall_card WHERE name IN ({marks})",
                    chunk,
                ):
                    if isinstance(oracle_id, str) and isinstance(name, str):
                        self.catalog_ids[name].add(oracle_id.lower())
                if _column_exists(db, "scryfall_card", "front_name"):
                    for (front,) in db.execute(
                        f"SELECT DISTINCT front_name FROM scryfall_card "
                        f"WHERE front_name IN ({marks}) AND name NOT IN ({marks})",
                        (*chunk, *chunk),
                    ):
                        if isinstance(front, str):
                            self.face_ambiguous.add(front)
            wanted = set(names)
            for (name,) in db.execute(
                "SELECT DISTINCT name FROM scryfall_card WHERE instr(name, ' // ') > 0"
            ):
                if isinstance(name, str):
                    for face in name.split(" // "):
                        if face in wanted and face != name:
                            self.face_ambiguous.add(face)
        # A local collection card carrying the same name under a different
        # Oracle ID contradicts a name-based (or differently-IDed) binding.
        self.local_ids: dict[str, set[str]] = defaultdict(set)
        if names and _table_exists(db, "card"):
            for chunk in _chunks(names):
                marks = ",".join("?" for _ in chunk)
                for name, oracle_id in db.execute(
                    f"SELECT oracle_name, oracle_id FROM card "
                    f"WHERE oracle_name IN ({marks}) AND oracle_id IS NOT NULL",
                    chunk,
                ):
                    if isinstance(name, str) and isinstance(oracle_id, str):
                        self.local_ids[name].add(oracle_id.lower())

    def consistent(self, card_name: object, oracle_id: object) -> bool:
        """Stored name/ID pair agrees globally, candidate set aside."""
        if not isinstance(card_name, str) or not card_name:
            return False
        if oracle_id is not None:
            if not isinstance(oracle_id, str) or not _ORACLE_ID.fullmatch(oracle_id.lower()):
                return False
            bound = oracle_id.lower()
            if self.catalog and (
                bound in self.catalog_conflict or self.catalog_name.get(bound) != card_name
            ):
                return False
            return self.local_ids.get(card_name, set()) <= {bound}
        if card_name in self.face_ambiguous:
            return False
        local = self.local_ids.get(card_name, set())
        if self.catalog:
            catalog = self.catalog_ids.get(card_name, set())
            return len(catalog) == 1 and local <= catalog
        return len(local) <= 1

    def bind(self, card_name: object, oracle_id: object) -> str | None:
        """Candidate Oracle ID for one stored row, or None when unproven."""
        if not self.consistent(card_name, oracle_id):
            return None
        if oracle_id is not None:
            bound = str(oracle_id).lower()
            return bound if self.cards.get(bound) == card_name else None
        named = self.unique_names.get(str(card_name))
        if named is None:
            return None
        if self.catalog and self.catalog_ids.get(str(card_name)) != {named}:
            return None
        if not self.local_ids.get(str(card_name), set()) <= {named}:
            return None
        return named


def _link_ok(
    card_id: object,
    linked_id: object,
    linked_name: object,
    card_name: object,
    oracle_id: object,
    recorded: bool,
) -> bool:
    """A linked collection card must not contradict the stored identity."""
    if not recorded or card_id is None:
        return True
    if linked_name != card_name:
        return False
    if isinstance(linked_id, str) and isinstance(oracle_id, str):
        return linked_id.lower() == oracle_id.lower()
    return True


def _guide_citation(url: object) -> str | None:
    """Reuse the existing safe URL and citation identity for Guide first."""
    if not isinstance(url, str) or "\\" in url or any(char.isspace() for char in url):
        return None
    return evidence._citation_identity(url)


def _guide_ref(family: str, citation: str, day: str, fields: tuple[object, ...]) -> str | None:
    registered = _GUIDE_CITATIONS.get(family)
    if registered is None or registered[1] != citation:
        return None
    for part in registered[0]:
        spec = _GUIDE_PACKS[part]
        if spec.day == day and (ref := spec.snapshot_ref(fields)) is not None:
            return ref
    return None


def ordering_for(
    db: sqlite3.Connection, cards: dict[str, str]
) -> tuple[dict[str, order.Ordering], bool]:
    """Ordering per Oracle ID for {oracle_id: canonical name}; plus availability."""
    if not cards:
        return {}, False
    if not (
        _column_exists(db, "observation", "source_id")
        and all(
            _column_exists(db, "source", column)
            for column in ("source_id", "title", "sha256", "data_class", "snapshot_date")
        )
    ):
        # An older schema cannot prove this cohort/guide's source. Do not
        # infer provenance from the name of a cohort or from a citation.
        return {oracle_id: order.evaluate((), ()) for oracle_id in cards}, False
    source_join = "JOIN source s ON s.source_id = o.source_id "
    source_cols = "o.source_id, s.sha256"
    source_meta = "s.title, s.data_class, s.snapshot_date"
    has_link = _column_exists(db, "observation", "card_id") and _table_exists(db, "card")
    guide_condition = "o.condition" if _column_exists(db, "observation", "condition") else "NULL"
    link_join = "LEFT JOIN card lc ON lc.card_id = o.card_id " if has_link else ""
    link_cols = "o.card_id, lc.oracle_id, lc.oracle_name" if has_link else "NULL, NULL, NULL"
    marks = ",".join("?" for _ in _COHORT_SOURCES)
    cohort_rows = db.execute(
        "SELECT o.cohort, o.card_name, o.numerator, o.denominator, o.snapshot, o.oracle_id, "
        f"{source_cols}, {link_cols}, {source_meta} FROM observation o {source_join}{link_join}{_BOUND}"
        f"AND o.cohort IN ({marks}) AND o.metric = 'inclusion_pct' AND o.data_class = ?",
        (TAM_COMMANDER_NAME, TAM_COMMANDER_NAME, *_COHORT_SOURCES, OBSERVED_THEME_DATA_CLASS),
    ).fetchall()
    guide_rows = db.execute(
        "SELECT o.metric, o.cohort, o.card_name, o.url, o.oracle_id, o.bracket_reported, "
        f"o.role, o.snapshot, {guide_condition}, {source_cols}, {link_cols}, {source_meta} "
        f"FROM observation o {source_join}{link_join}{_BOUND}"
        "AND o.cohort GLOB 'tam:guide:*' AND o.data_class = ?",
        (TAM_COMMANDER_NAME, TAM_COMMANDER_NAME, OBSERVED_THEME_DATA_CLASS),
    ).fetchall()
    row_names = {row[1] for row in cohort_rows if isinstance(row[1], str)} | {
        row[2] for row in guide_rows if isinstance(row[2], str)
    }
    row_ids = {row[5].lower() for row in cohort_rows if isinstance(row[5], str)} | {
        row[4].lower() for row in guide_rows if isinstance(row[4], str)
    }
    identity = _Identity(db, cards, row_names, row_ids)

    # Nominal denominators: distinct admissible, identity-consistent rows of
    # one snapshot and one source; ties or mixtures quarantine the cohort.
    denominators: dict[str, Counter[int]] = defaultdict(Counter)
    snapshots: dict[str, set[str]] = defaultdict(set)
    sources: dict[str, set[str]] = defaultdict(set)
    seen: set[tuple[object, ...]] = set()
    admissible: list[tuple[object, ...]] = []
    wrong_dates: set[str] = set()
    rejected: dict[str, list[order.CohortRow]] = defaultdict(list)
    front_candidates: dict[str, list[str]] = defaultdict(list)
    for candidate, canonical_name in cards.items():
        front, separator, _ = canonical_name.partition(" // ")
        if separator:
            front_candidates[front].append(candidate)

    def reject(cohort: str, candidate: str | None, reason: str) -> None:
        if candidate not in cards or candidate is None:
            return
        source: order.SourceKind = "edhrec" if ":edhrec_" in cohort else "archidekt"
        rejected[candidate].append(
            order.CohortRow(
                source=source,
                bracket=int(cohort.rsplit(":", 1)[1]),
                n=None,
                total=None,
                status="unknown",
                attested=False,
                classification=reason,
            )
        )

    for row in cohort_rows:
        cohort, card_name, n, total, snapshot, oracle_id = row[:6]
        source_id, _digest, card_id, linked_id, linked_name = row[6:11]
        date = evidence._date(snapshot)
        spec = _COHORT_SOURCES.get(cohort) if isinstance(cohort, str) else None
        source_ref = spec.snapshot_ref((*row[6:8], *row[11:])) if spec is not None else None
        count = n if isinstance(n, int) and not isinstance(n, bool) else None
        denom = total if isinstance(total, int) and not isinstance(total, bool) else None
        valid = count is not None and denom is not None and 0 <= count <= denom and denom > 0
        if not isinstance(cohort, str) or spec is None:
            continue
        if not identity.consistent(card_name, oracle_id) or not _link_ok(
            card_id, linked_id, linked_name, card_name, oracle_id, has_link
        ):
            recorded_id = oracle_id.lower() if isinstance(oracle_id, str) else None
            reject(cohort, recorded_id, "Record identity unverified")
            if (
                oracle_id is None
                and isinstance(card_name, str)
                and card_name in identity.face_ambiguous
            ):
                for candidate in front_candidates.get(card_name, ()):
                    reject(cohort, candidate, "Ambiguous front-face name")
            continue
        if date is None or source_ref is None:
            reject(
                cohort, identity.bind(card_name, oracle_id), "Record source or date not attested"
            )
            continue
        if date != spec.day:
            # Quarantine mixed capture dates only when both are actually
            # linked to this approved source, not an unrelated source.
            if valid:
                wrong_dates.add(cohort)
            reject(cohort, identity.bind(card_name, oracle_id), "Record date differs from source")
            continue
        admissible.append(row)
        key = (cohort, card_name, n, total, date, oracle_id, source_id)
        if not valid or denom is None or key in seen:
            continue
        seen.add(key)
        denominators[cohort][denom] += 1
        snapshots[cohort].add(date)
        sources[cohort].add(source_ref)
    nominal: dict[str, tuple[int, str, int, str]] = {}
    conflicted: set[str] = set()
    for cohort, counter in denominators.items():
        ranked = counter.most_common()
        tied = len(ranked) > 1 and ranked[0][1] == ranked[1][1]
        if cohort in wrong_dates or tied or len(snapshots[cohort]) > 1 or len(sources[cohort]) > 1:
            conflicted.add(cohort)
            continue
        nominal[cohort] = (
            ranked[0][0],
            next(iter(snapshots[cohort])),
            ranked[0][1],
            next(iter(sources[cohort])),
        )

    cohorts: dict[str, list[order.CohortRow]] = defaultdict(list)
    bound_evidence = bool(nominal)
    for row in admissible:
        cohort, card_name, n, total, snapshot, oracle_id = row[:6]
        source_id, digest = row[6], row[7]
        bound = identity.bind(card_name, oracle_id)
        if bound is None or not isinstance(cohort, str):
            continue
        source: order.SourceKind = "edhrec" if ":edhrec_" in cohort else "archidekt"
        count = n if isinstance(n, int) and not isinstance(n, bool) else None
        denom = total if isinstance(total, int) and not isinstance(total, bool) else None
        valid = count is not None and denom is not None and 0 <= count <= denom and denom > 0
        classification = evidence._cohort_classification(cohort)
        if cohort in conflicted:
            # Quarantined: no count, snapshot or attestation is presented as
            # verified for a cohort whose snapshots/denominators conflict.
            cohorts[bound].append(
                order.CohortRow(
                    source=source,
                    bracket=int(cohort.rsplit(":", 1)[1]),
                    n=None,
                    total=None,
                    status="conflict",
                    attested=False,
                    snapshot_date=None,
                    classification=classification
                    + "; conflicting cohort snapshots/denominators, quarantined",
                )
            )
            bound_evidence = True
            continue
        if not valid:
            cohorts[bound].append(
                order.CohortRow(
                    source=source,
                    bracket=int(cohort.rsplit(":", 1)[1]),
                    n=None,
                    total=None,
                    status="unknown",
                    attested=False,
                    snapshot_date=evidence._date(snapshot),
                    classification=classification + "; malformed count, excluded",
                )
            )
            continue
        bound_evidence = True
        cohorts[bound].append(
            order.CohortRow(
                source=source,
                bracket=int(cohort.rsplit(":", 1)[1]),
                n=count,
                total=denom,
                status="recorded",
                attested=source == "edhrec",
                snapshot_date=evidence._date(snapshot),
                classification=classification,
                source_ref=evidence._snapshot_ref(source_id, digest),
            )
        )
    guides: dict[str, list[order.GuideRelation]] = defaultdict(list)
    for row in guide_rows:
        metric, cohort, card_name, url, oracle_id, bracket, role, snapshot, condition = row[:9]
        _source_id, _digest, card_id, linked_id, linked_name = row[9:14]
        family = str(cohort).removeprefix("tam:guide:")
        retrieved_at = evidence._date(snapshot)
        citation = _guide_citation(url)
        source_ref = (
            _guide_ref(family, citation, retrieved_at, (*row[9:11], *row[14:]))
            if citation is not None and retrieved_at is not None
            else None
        )
        kind = _GUIDE_KINDS.get(metric) if isinstance(metric, str) else None
        # Guide identity is Oracle-bound only; a missing ID never binds by name.
        bound = identity.bind(card_name, oracle_id) if oracle_id is not None else None
        if (
            kind is None
            or bound is None
            or citation is None
            or retrieved_at is None
            or source_ref is None
            or not _link_ok(card_id, linked_id, linked_name, card_name, oracle_id, has_link)
        ):
            continue
        bound_evidence = True
        guides[bound].append(
            order.GuideRelation(
                source=family,
                url=citation,
                kind=kind,
                bracket_reported=bracket if isinstance(bracket, str) else None,
                role=role if isinstance(role, str) else None,
                condition=condition if isinstance(condition, str) else None,
                retrieved_at=retrieved_at,
                source_ref=source_ref,
            )
        )
    result: dict[str, order.Ordering] = {}
    for oracle_id in cards:
        rows = list(cohorts.get(oracle_id, ()))
        present = {(row.source, row.bracket) for row in rows}
        for cohort, (total, snapshot_date, modal_rows, source_ref) in nominal.items():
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
                        classification=evidence._cohort_classification(cohort)
                        + f"; nominal denominator {total} is modal among "
                        f"commander-bound rows from one snapshot "
                        f"({modal_rows} rows carry it)",
                        source_ref=source_ref,
                        nominal_rows=modal_rows,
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
        ordering = order.evaluate(tuple(rows), tuple(guides.get(oracle_id, ())))
        declined = tuple(dict.fromkeys(rejected.get(oracle_id, ())))
        result[oracle_id] = (
            replace(
                ordering,
                brackets=tuple(
                    replace(
                        bracket,
                        alternatives=bracket.alternatives
                        + tuple(row for row in declined if row.bracket == bracket.bracket),
                    )
                    for bracket in ordering.brackets
                ),
            )
            if declined
            else ordering
        )
    return result, bound_evidence
