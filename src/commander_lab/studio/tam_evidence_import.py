"""Import the validated TAM evidence datasets as separated cohort observations.

Reads the dataset files under ``data/research/tam_evidence_20261211/`` (or a copy of
that folder) into the Studio store. Every cohort stays separate with its own
denominator, source and snapshot date; cohorts are never pooled, unknown is never
written as zero, and inclusion is selection/provenance evidence only -- it never
feeds blind ratings and no rating is released here.

Cohorts written (metric ``inclusion_pct`` unless noted):

- ``tam:edhrec_bracket:{2,3,4,5}`` -- EDHREC bracket-variant card signals
  (variant classification, not owner-verified; B5 denominator is thin).
- ``tam:edhrec_overall`` -- EDHREC overall card signals without a bracket split.
- ``tam:archidekt_bracket:{1,2,3,4,5,none}`` -- inclusion computed from the valid
  unique captured Archidekt lists, grouped by author-declared bracket.
- ``tam:curated_bracket:{2,3,4}`` -- inclusion from the complete curated
  reference lists, grouped by source-reported bracket.
- ``tam:topdeck_tournament`` -- inclusion from captured tournament lists
  (own cohort, no bracket label).
- ``tam:guide:<source>`` -- metric ``guide_recommendation``; one row per card a
  guide positively recommends. Mentions, conditional notes and cuts are not
  recommendations and are not written. No denominator: a guide is one voice,
  not a deck sample.

The import is transactional and idempotent: prior rows of these cohorts are
replaced, never added to.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from .store import DataClass, StudioStore, sha256_file
from .tam_import import OBSERVED_THEME_DATA_CLASS, TAM_COMMANDER_NAME, _bound_import

EVIDENCE_DATA_CLASS = OBSERVED_THEME_DATA_CLASS

# Colon-terminated entries delete by prefix; singleton cohorts delete by
# exact match so a future cohort sharing the stem is never wiped.
_COHORT_PREFIXES = (
    "tam:edhrec_bracket:",
    "tam:archidekt_bracket:",
    "tam:curated_bracket:",
    "tam:guide:",
)
_COHORT_EXACT = ("tam:edhrec_overall", "tam:topdeck_tournament")

# One prepared observation row:
# (cohort, card_name, metric, value, numerator, denominator, url, snapshot, source_key)
_Row = tuple[str, str, str, float | None, int | None, int | None, str | None, str | None, str]


def _load(directory: Path, name: str) -> dict[str, object] | None:
    path = directory / name
    if not path.is_file():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    return raw if isinstance(raw, dict) else None


def _signal_rows(
    payload: dict[str, object], cohort: str, source_key: str, rows: list[_Row]
) -> dict[str, object]:
    seen: set[str] = set()
    denominators: set[int] = set()
    written = 0
    skipped = 0
    for row in payload.get("rows") or []:
        if not isinstance(row, dict):
            skipped += 1
            continue
        card = row.get("card")
        numerator = row.get("num_decks")
        denominator = row.get("potential_decks")
        if (
            not isinstance(card, str)
            or not card
            or card == TAM_COMMANDER_NAME
            or card in seen
            or type(numerator) is not int
            or type(denominator) is not int
            or denominator <= 0
            or not 0 <= numerator <= denominator
        ):
            skipped += 1
            continue
        seen.add(card)
        denominators.add(denominator)
        snapshot = row.get("snapshot_date")
        rows.append(
            (
                cohort,
                card,
                "inclusion_pct",
                round((numerator * 100.0) / denominator, 4),
                numerator,
                denominator,
                None,
                snapshot if isinstance(snapshot, str) else None,
                source_key,
            )
        )
        written += 1
    return {
        "cohort": cohort,
        "cards": written,
        "skipped_rows": skipped,
        "denominators": sorted(denominators),
    }


def _deck_inclusion_rows(
    cohorts: dict[str, list[list[str]]],
    snapshot: str | None,
    source_key: str,
    rows: list[_Row],
) -> dict[str, dict[str, object]]:
    """Inclusion n/N per cohort from complete captured lists.

    Only cards present in at least one captured list get a row; absence from a
    captured sample is not written as a recorded zero for the whole card pool.
    """
    summary: dict[str, dict[str, object]] = {}
    for cohort, decks in sorted(cohorts.items()):
        if not decks:
            continue
        counts: Counter[str] = Counter()
        for deck in decks:
            counts.update(set(deck))
        total = len(decks)
        for card, numerator in sorted(counts.items()):
            rows.append(
                (
                    cohort,
                    card,
                    "inclusion_pct",
                    round((numerator * 100.0) / total, 4),
                    numerator,
                    total,
                    None,
                    snapshot,
                    source_key,
                )
            )
        summary[cohort] = {"decks": total, "cards": len(counts)}
    return summary


def _archidekt_cohorts(directory: Path) -> tuple[dict[str, list[list[str]]], dict[str, object]]:
    cohorts: dict[str, list[list[str]]] = {}
    seen_fingerprints: set[str] = set()
    captured = valid = duplicates = 0
    collected_dates: set[str] = set()
    for path in sorted(directory.glob("tam_archidekt_decks_*.json")):
        payload = _load(directory, path.name)
        if payload is None:
            continue
        collected = payload.get("collected_on")
        if isinstance(collected, str) and collected:
            collected_dates.add(collected)
        for deck in payload.get("decks") or []:
            if not isinstance(deck, dict):
                continue
            captured += 1
            if deck.get("valid_100") is not True or deck.get("valid") is not True:
                continue
            fingerprint = deck.get("fingerprint")
            if isinstance(fingerprint, str):
                if fingerprint in seen_fingerprints:
                    duplicates += 1
                    continue
                seen_fingerprints.add(fingerprint)
            cards = [
                card["name"]
                for card in deck.get("cards") or []
                if isinstance(card, dict)
                and isinstance(card.get("name"), str)
                and card["name"] != TAM_COMMANDER_NAME
            ]
            if not cards:
                continue
            valid += 1
            bracket = deck.get("bracket_reported")
            label = str(bracket) if type(bracket) is int and 1 <= bracket <= 5 else "none"
            cohorts.setdefault(f"tam:archidekt_bracket:{label}", []).append(cards)
    return cohorts, {
        "captured": captured,
        "valid_unique": valid,
        "duplicates_dropped": duplicates,
        # Snapshot comes from the dataset provenance, never hardcoded; mixed
        # collection dates stay unknown instead of picking one silently.
        "snapshot": collected_dates.pop() if len(collected_dates) == 1 else None,
    }


def _curated_cohorts(
    payload: dict[str, object],
) -> tuple[dict[str, list[list[str]]], list[list[str]]]:
    curated: dict[str, list[list[str]]] = {}
    for reference in payload.get("curated_references") or []:
        if not isinstance(reference, dict) or reference.get("complete") is not True:
            continue
        bracket = reference.get("source_reported_bracket")
        if type(bracket) is not int or not 1 <= bracket <= 5:
            continue
        cards = [
            card["name"]
            for card in reference.get("cards") or []
            if isinstance(card, dict)
            and isinstance(card.get("name"), str)
            and card["name"] != TAM_COMMANDER_NAME
        ]
        if cards:
            curated.setdefault(f"tam:curated_bracket:{bracket}", []).append(cards)
    tournament: list[list[str]] = []
    topdeck = payload.get("topdeck_tournament_decks")
    if isinstance(topdeck, dict):
        for deck in topdeck.get("tam_tournament_decks") or []:
            if not isinstance(deck, dict) or deck.get("complete") is not True:
                continue
            cards = [
                card["name"]
                for card in deck.get("cards") or []
                if isinstance(card, dict)
                and isinstance(card.get("name"), str)
                and card["name"] != TAM_COMMANDER_NAME
            ]
            if cards:
                tournament.append(cards)
    return curated, tournament


def _guide_rows(directory: Path, rows: list[_Row]) -> dict[str, dict[str, object]]:
    summary: dict[str, dict[str, object]] = {}
    seen: set[tuple[str, str]] = set()
    for path in sorted(directory.glob("tam_guide_evidence_*.json")):
        payload = _load(directory, path.name)
        if payload is None:
            continue
        retrieved = payload.get("retrieved_at")
        snapshot = retrieved if isinstance(retrieved, str) else None
        for row in payload.get("recommendations") or []:
            if not isinstance(row, dict) or row.get("kind") != "recommended":
                continue
            card = row.get("card")
            source = row.get("source")
            if (
                not isinstance(card, str)
                or not card
                or card == TAM_COMMANDER_NAME
                or not isinstance(source, str)
                or not source
                or (source, card) in seen
            ):
                continue
            seen.add((source, card))
            cohort = f"tam:guide:{source}"
            url = row.get("url")
            rows.append(
                (
                    cohort,
                    card,
                    "guide_recommendation",
                    None,
                    None,
                    None,
                    url if isinstance(url, str) else None,
                    snapshot,
                    path.name,
                )
            )
            entry = summary.setdefault(cohort, {"recommended_cards": 0})
            entry["recommended_cards"] = int(entry["recommended_cards"]) + 1
    return summary


def import_tam_evidence_datasets(
    store: StudioStore,
    directory: str | Path,
    *,
    commander_name: str = TAM_COMMANDER_NAME,
) -> dict[str, object]:
    """Import the validated TAM evidence datasets as separated cohort observations."""
    folder = Path(directory)
    if not folder.is_dir():
        raise ValueError(f"evidence dataset folder not found: {folder}")

    rows: list[_Row] = []
    cohorts_summary: dict[str, object] = {}

    for bracket in (2, 3, 4, 5):
        name = f"tam_bracket_signals_b{bracket}.json"
        payload = _load(folder, name)
        if payload is not None:
            cohorts_summary[f"tam:edhrec_bracket:{bracket}"] = _signal_rows(
                payload, f"tam:edhrec_bracket:{bracket}", name, rows
            )
    overall = _load(folder, "tam_card_signals.json")
    if overall is not None:
        cohorts_summary["tam:edhrec_overall"] = _signal_rows(
            overall, "tam:edhrec_overall", "tam_card_signals.json", rows
        )

    archidekt, archidekt_counts = _archidekt_cohorts(folder)
    archidekt_snapshot = archidekt_counts.get("snapshot")
    cohorts_summary.update(
        _deck_inclusion_rows(
            archidekt,
            archidekt_snapshot if isinstance(archidekt_snapshot, str) else None,
            "tam_archidekt_decks",
            rows,
        )
    )

    curated_payload = _load(folder, "tam_curated_references.json")
    if curated_payload is not None:
        curated, tournament = _curated_cohorts(curated_payload)
        collected = curated_payload.get("collected_on")
        snapshot = collected if isinstance(collected, str) else None
        cohorts_summary.update(
            _deck_inclusion_rows(curated, snapshot, "tam_curated_references.json", rows)
        )
        cohorts_summary.update(
            _deck_inclusion_rows(
                {"tam:topdeck_tournament": tournament},
                snapshot,
                "tam_curated_references.json",
                rows,
            )
        )

    cohorts_summary.update(_guide_rows(folder, rows))

    if not rows:
        raise ValueError(f"no TAM evidence datasets found in {folder}")

    source_ids: dict[str, str] = {}
    with _bound_import(store, commander_name), store.connection as db:
        for prefix in _COHORT_PREFIXES:
            db.execute(
                "DELETE FROM observation WHERE data_class = ? AND substr(cohort, 1, ?) = ?",
                (EVIDENCE_DATA_CLASS, len(prefix), prefix),
            )
        for cohort in _COHORT_EXACT:
            db.execute(
                "DELETE FROM observation WHERE data_class = ? AND cohort = ?",
                (EVIDENCE_DATA_CLASS, cohort),
            )
        for cohort, card, metric, value, numerator, denominator, url, snapshot, key in rows:
            if key not in source_ids:
                path = folder / key
                if path.is_file():
                    digest = sha256_file(path)
                else:
                    # Deck cohorts span several part files; bind the source
                    # to the exact part-file bytes (name + content, sorted).
                    combined = hashlib.sha256()
                    for part in sorted(folder.glob(f"{key}_*.json")):
                        combined.update(part.name.encode("utf-8"))
                        combined.update(part.read_bytes())
                    digest = combined.hexdigest()
                source_ids[key] = store.register_source(
                    data_class=DataClass.ORIGINAL_SOURCE,
                    title=key,
                    sha256=digest,
                    snapshot_date=snapshot,
                )
            card_id = store.card_id_by_oracle_or_name(None, card)
            db.execute(
                "INSERT INTO observation(card_id, card_name, metric, cohort, value, "
                "numerator, denominator, data_class, url, snapshot, source_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    card_id,
                    card,
                    metric,
                    cohort,
                    value,
                    numerator,
                    denominator,
                    EVIDENCE_DATA_CLASS,
                    url,
                    snapshot,
                    source_ids[key],
                ),
            )

    return {
        "commander": commander_name,
        "data_class": EVIDENCE_DATA_CLASS,
        "observations_written": len(rows),
        "archidekt": archidekt_counts,
        "cohorts": cohorts_summary,
    }
