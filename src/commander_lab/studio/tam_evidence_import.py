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


# One prepared observation row:
# (cohort, card_name, metric, value, numerator, denominator, url, snapshot, source_key)
_Row = tuple[str, str, str, float | None, int | None, int | None, str | None, str | None, str]


def _load(directory: Path, name: str) -> dict[str, object] | None:
    path = directory / name
    if not path.is_file():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    return raw if isinstance(raw, dict) else None


def _as_list(value: object) -> list[object]:
    return value if isinstance(value, list) else []


def _signal_rows(
    payload: dict[str, object], cohort: str, source_key: str, rows: list[_Row]
) -> dict[str, object]:
    seen: dict[str, tuple[int, int]] = {}
    quarantined: set[str] = set()
    denominators: set[int] = set()
    written = 0
    skipped = 0
    for row in _as_list(payload.get("rows")):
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
            or type(numerator) is not int
            or type(denominator) is not int
            or denominator <= 0
            or not 0 <= numerator <= denominator
        ):
            skipped += 1
            continue
        if card in quarantined:
            skipped += 1
            continue
        prior = seen.get(card)
        if prior is not None:
            skipped += 1
            if prior != (numerator, denominator):
                # Conflicting duplicate rows are quarantined, never first-wins.
                quarantined.add(card)
                rows[:] = [r for r in rows if not (r[0] == cohort and r[1] == card)]
                written -= 1
            continue
        seen[card] = (numerator, denominator)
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
        "quarantined_cards": sorted(quarantined),
        "denominators": sorted(denominators),
    }


_BASIC_LANDS = frozenset(
    {
        "Plains",
        "Island",
        "Swamp",
        "Mountain",
        "Forest",
        "Wastes",
        "Snow-Covered Plains",
        "Snow-Covered Island",
        "Snow-Covered Swamp",
        "Snow-Covered Mountain",
        "Snow-Covered Forest",
    }
)


def _validated_deck_cards(
    raw: object, *, expected_total: int, commander_in_cards: bool
) -> list[str] | None:
    """Card names (commander removed) iff the list is a legal-size Tam deck.

    Quantities must be positive integers, the total must match exactly, Tam
    must appear exactly once (in the cards, or as the separate commander for
    curated 99-card mainboards), and singleton holds except basic lands.
    Flags in the dataset are never trusted on their own.
    """
    entries = _as_list(raw)
    if not entries:
        return None
    counts: Counter[str] = Counter()
    for entry in entries:
        if not isinstance(entry, dict):
            return None
        name, quantity = entry.get("name"), entry.get("quantity")
        if not isinstance(name, str) or not name or type(quantity) is not int or quantity <= 0:
            return None
        counts[name] += quantity
    if sum(counts.values()) != expected_total:
        return None
    if commander_in_cards:
        if counts.get(TAM_COMMANDER_NAME) != 1:
            return None
    elif TAM_COMMANDER_NAME in counts:
        return None
    if any(qty > 1 and name not in _BASIC_LANDS for name, qty in counts.items()):
        return None
    return [name for name in counts if name != TAM_COMMANDER_NAME]


def _deck_fingerprint(raw: object) -> str:
    """Recomputed fingerprint over sorted name+quantity, never the declared hash."""
    parts = []
    for entry in _as_list(raw):
        if isinstance(entry, dict):
            parts.append(f"{entry.get('name')}x{entry.get('quantity')}")
    return hashlib.sha256("\n".join(sorted(parts)).encode("utf-8")).hexdigest()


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
    seen_fingerprints: dict[str, str] = {}
    seen_ids: dict[object, str] = {}
    captured = valid = duplicates = quarantined = rejected = 0
    collected_dates: set[str] = set()
    parts: list[int] = []
    expected: dict[str, object] = {}
    for path in sorted(directory.glob("tam_archidekt_decks_*.json")):
        payload = _load(directory, path.name)
        if payload is None:
            continue
        part = payload.get("part")
        if type(part) is int:
            parts.append(part)
        summary = payload.get("summary")
        if isinstance(summary, dict) and isinstance(summary.get("archidekt"), dict):
            expected = summary["archidekt"]
        collected = payload.get("collected_on")
        if isinstance(collected, str) and collected:
            collected_dates.add(collected)
        for deck in _as_list(payload.get("decks")):
            if not isinstance(deck, dict):
                continue
            captured += 1
            bracket = deck.get("bracket_reported")
            label = str(bracket) if type(bracket) is int and 1 <= bracket <= 5 else "none"
            cards = _validated_deck_cards(
                deck.get("cards"), expected_total=100, commander_in_cards=True
            )
            commander_cards = deck.get("commander_category_cards")
            if (
                deck.get("valid_100") is not True
                or deck.get("valid") is not True
                or cards is None
                or (isinstance(commander_cards, list) and TAM_COMMANDER_NAME not in commander_cards)
                or deck.get("singleton_violations") not in (None, [])
                or deck.get("banned_hits") not in (None, [])
            ):
                rejected += 1
                continue
            fingerprint = _deck_fingerprint(deck.get("cards"))
            deck_id = deck.get("id")
            prior_label = seen_fingerprints.get(fingerprint)
            if deck_id is not None and deck_id in seen_ids:
                prior_label = seen_ids[deck_id]
            if prior_label is not None:
                if prior_label != label:
                    quarantined += 1
                else:
                    duplicates += 1
                continue
            seen_fingerprints[fingerprint] = label
            if deck_id is not None:
                seen_ids[deck_id] = label
            valid += 1
            cohorts.setdefault(f"tam:archidekt_bracket:{label}", []).append(cards)
    if parts and sorted(parts) != list(range(1, max(parts) + 1)):
        raise ValueError(f"archidekt dataset parts incomplete: {sorted(parts)}")
    # A declared summary is an attestation: a missing part file must fail
    # loudly instead of silently replacing full evidence with a subset.
    detail = expected.get("detail_captured")
    if type(detail) is int and detail != captured:
        raise ValueError(
            f"archidekt dataset incomplete: summary says {detail} captured, found {captured}"
        )
    declared_valid = expected.get("valid")
    if type(declared_valid) is int and declared_valid != valid:
        raise ValueError(
            f"archidekt dataset mismatch: summary says {declared_valid} valid, validated {valid}"
        )
    return cohorts, {
        "captured": captured,
        "valid_unique": valid,
        "duplicates_dropped": duplicates,
        "quarantined_conflicts": quarantined,
        "rejected_invalid": rejected,
        "metadata_decks_seen": expected.get("metadata_decks_seen"),
        "classification": "author-declared bracket, captured sample (not owner-verified)",
        "snapshot": collected_dates.pop() if len(collected_dates) == 1 else None,
    }


def _curated_cohorts(
    payload: dict[str, object],
) -> tuple[dict[str, list[list[str]]], list[list[str]]]:
    curated: dict[str, list[list[str]]] = {}
    seen: set[str] = set()
    for reference in _as_list(payload.get("curated_references")):
        if not isinstance(reference, dict) or reference.get("complete") is not True:
            continue
        bracket = reference.get("source_reported_bracket")
        if type(bracket) is not int or not 1 <= bracket <= 5:
            continue
        if reference.get("commander") != TAM_COMMANDER_NAME:
            continue
        cards = _validated_deck_cards(
            reference.get("cards"), expected_total=99, commander_in_cards=False
        )
        fingerprint = _deck_fingerprint(reference.get("cards"))
        if cards is None or fingerprint in seen:
            continue
        seen.add(fingerprint)
        curated.setdefault(f"tam:curated_bracket:{bracket}", []).append(cards)
    tournament: list[list[str]] = []
    topdeck = payload.get("topdeck_tournament_decks")
    if isinstance(topdeck, dict):
        for deck in _as_list(topdeck.get("tam_tournament_decks")):
            if not isinstance(deck, dict) or deck.get("complete") is not True:
                continue
            if deck.get("commander") != TAM_COMMANDER_NAME:
                continue
            cards = _validated_deck_cards(
                deck.get("cards"), expected_total=100, commander_in_cards=True
            )
            fingerprint = _deck_fingerprint(deck.get("cards"))
            if cards is None or fingerprint in seen:
                continue
            seen.add(fingerprint)
            tournament.append(cards)
    return curated, tournament


_GUIDE_METRICS = {
    "recommended": "guide_recommendation",
    "conditional": "guide_conditional",
    "mention": "guide_mention",
    "recommended_cut": "guide_recommended_cut",
}


def _guide_rows(directory: Path, rows: list[_Row]) -> dict[str, dict[str, object]]:
    """All attributed guide relations, each kind its own metric, never n/N.

    Positive rows alone are not promotion authority (#2254): conditional,
    mention and cut relations stay visible so same-source conflicts (e.g.
    recommended in one bracket, conditional in another) remain detectable.
    Rows without a resolved Oracle identity are kept unassigned and counted.
    """
    summary: dict[str, dict[str, object]] = {}
    seen: set[tuple[str, str, str]] = set()
    parts: list[int] = []
    for path in sorted(directory.glob("tam_guide_evidence_*.json")):
        payload = _load(directory, path.name)
        if payload is None:
            continue
        part = payload.get("part")
        if type(part) is int:
            parts.append(part)
        retrieved = payload.get("retrieved_at")
        snapshot = retrieved if isinstance(retrieved, str) else None
        for row in _as_list(payload.get("recommendations")):
            if not isinstance(row, dict):
                continue
            kind = row.get("kind")
            metric = _GUIDE_METRICS.get(kind) if isinstance(kind, str) else None
            card = row.get("card")
            source = row.get("source")
            if (
                metric is None
                or not isinstance(card, str)
                or not card
                or card == TAM_COMMANDER_NAME
                or not isinstance(source, str)
                or not source
                or (source, card, metric) in seen
            ):
                continue
            seen.add((source, card, metric))
            cohort = f"tam:guide:{source}"
            url = row.get("url")
            rows.append(
                (
                    cohort,
                    card,
                    metric,
                    None,
                    None,
                    None,
                    url if isinstance(url, str) else None,
                    snapshot,
                    path.name,
                )
            )
            entry = summary.setdefault(
                cohort,
                {"recommended_cards": 0, "relations": {}, "unresolved_identity": 0},
            )
            relations = entry["relations"]
            if isinstance(relations, dict):
                relations[metric] = int(relations.get(metric, 0)) + 1
            if metric == "guide_recommendation":
                count = entry["recommended_cards"]
                entry["recommended_cards"] = (count if type(count) is int else 0) + 1
                if not row.get("oracle_id"):
                    unresolved = entry["unresolved_identity"]
                    entry["unresolved_identity"] = (
                        unresolved if type(unresolved) is int else 0
                    ) + 1
    if parts and sorted(parts) != list(range(1, max(parts) + 1)):
        raise ValueError(f"guide evidence parts incomplete: {sorted(parts)}")
    return summary


def import_tam_evidence_datasets(
    store: StudioStore,
    directory: str | Path,
    *,
    commander_name: str = TAM_COMMANDER_NAME,
) -> dict[str, object]:
    """Import the validated TAM evidence datasets as separated cohort observations."""
    if commander_name != TAM_COMMANDER_NAME:
        raise ValueError(
            f"TAM evidence can only bind to {TAM_COMMANDER_NAME!r}, not {commander_name!r}"
        )
    folder = Path(directory)
    if not folder.is_dir():
        raise ValueError(f"evidence dataset folder not found: {folder}")

    rows: list[_Row] = []
    cohorts_summary: dict[str, object] = {}

    for bracket in (2, 3, 4, 5):
        name = f"tam_bracket_signals_b{bracket}.json"
        payload = _load(folder, name)
        if payload is not None:
            declared = payload.get("bracket")
            if declared is not None and declared != bracket:
                raise ValueError(f"{name} declares bracket {declared!r}, expected {bracket}")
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
    for cohort, entry in cohorts_summary.items():
        if isinstance(entry, dict) and "classification" not in entry:
            if cohort.startswith("tam:edhrec_bracket:"):
                entry["classification"] = (
                    "EDHREC bracket-variant classification, category-capped signals"
                    + ("; thin denominator" if cohort.endswith(":5") else "")
                )
            elif cohort == "tam:edhrec_overall":
                entry["classification"] = "EDHREC overall signals, no bracket split"
            elif cohort.startswith("tam:archidekt_bracket:"):
                entry["classification"] = "author-declared bracket, captured sample"
            elif cohort.startswith("tam:curated_bracket:"):
                entry["classification"] = "curated reference lists, source-reported bracket"
            elif cohort == "tam:topdeck_tournament":
                entry["classification"] = "tournament lists (TopDeck.gg), no bracket label"
            elif cohort.startswith("tam:guide:"):
                entry["classification"] = (
                    "attributed guide relations, 4-player-table evidence; "
                    "not large-pod suitability, no deck denominator"
                )

    if not rows:
        raise ValueError(f"no TAM evidence datasets found in {folder}")

    source_ids: dict[str, str] = {}
    # Replace only cohorts this import actually carries: a partial dataset
    # folder must never silently delete evidence it did not bring.
    present_cohorts = sorted({row[0] for row in rows})
    with _bound_import(store, commander_name), store.connection as db:
        for cohort in present_cohorts:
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
