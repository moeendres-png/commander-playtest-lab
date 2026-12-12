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
- ``tam:guide:<source>`` -- recommendations, mentions, conditional notes and
  cuts are separate metrics. No denominator: a guide is one voice, not a deck sample.

The import is transactional and idempotent: prior rows of these cohorts are
replaced, never added to.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import uuid
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from .store import DataClass, StudioStore
from .tam_import import OBSERVED_THEME_DATA_CLASS, TAM_COMMANDER_NAME, _bound_import

EVIDENCE_DATA_CLASS = OBSERVED_THEME_DATA_CLASS


# One prepared observation row: (cohort, card_name, metric, value, numerator,
# denominator, url, snapshot, source_key, oracle_id, bracket_reported, role,
# condition).
# oracle_id None means resolve by exact name; "" means explicitly unassigned
# (unresolved identity must never be bound by name); a value binds by Oracle
# identity only and is stored even when the card is not owned, so a known
# identity never degrades to unknown. bracket_reported/role carry the guide
# context through storage instead of dropping it after deduplication.
_Row = tuple[
    str,
    str,
    str,
    float | None,
    int | None,
    int | None,
    str | None,
    str | None,
    str,
    str | None,
    str | None,
    str | None,
    str | None,
]


# Bound the complete byte snapshot, not each file in isolation. Only the
# explicitly supported evidence families belong to this import.
_MAX_INPUT_BYTES = 16 * 1024 * 1024
_MAX_INPUT_FILES = 128
_SINGLE_FILES = frozenset(
    {
        "tam_card_signals.json",
        "tam_curated_references.json",
        *(f"tam_bracket_signals_b{n}.json" for n in (2, 3, 4, 5)),
    }
)
_ARCHIDEKT = "tam_archidekt_decks"
_GUIDES = "tam_guide_evidence"
_Snapshot = Mapping[str, bytes]


def _snapshot(directory: Path) -> _Snapshot:
    """Freeze sorted names and raw bytes once, before any row or source is written."""
    files: dict[str, bytes] = {}
    remaining = _MAX_INPUT_BYTES
    try:
        paths: list[Path] = []
        for path in directory.iterdir():
            if path.name in _SINGLE_FILES or (
                path.name.startswith((_ARCHIDEKT + "_", _GUIDES + "_"))
                and path.name.endswith(".json")
            ):
                if len(paths) >= _MAX_INPUT_FILES:
                    raise ValueError("too many evidence inputs")
                paths.append(path)
        for path in sorted(paths, key=lambda p: p.name):
            if path.is_symlink() or not path.is_file() or path.name in files:
                raise ValueError("evidence input must be a unique regular file")
            with path.open("rb") as stream:
                raw = stream.read(remaining + 1)
            if len(raw) > remaining:
                raise ValueError("evidence input byte budget exceeded")
            remaining -= len(raw)
            files[path.name] = raw
    except OSError as error:
        raise ValueError("evidence input unreadable") from error
    return MappingProxyType(files)


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate evidence field")
    return result


def _load(files: _Snapshot, name: str) -> dict[str, object]:
    try:
        raw = json.loads(files[name].decode("utf-8"), object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError) as error:
        raise ValueError(f"evidence dataset unreadable: {name}") from error
    if not isinstance(raw, dict):
        raise ValueError(f"evidence dataset structurally invalid: {name}")
    return raw


def _source_digest(files: _Snapshot, key: str) -> str:
    if key != _ARCHIDEKT:
        return hashlib.sha256(files[key]).hexdigest()
    # Existing public lock: lexical filename + exact bytes, without separators.
    combined = hashlib.sha256()
    for name, raw in files.items():
        if name.startswith(_ARCHIDEKT + "_"):
            combined.update(name.encode("utf-8"))
            combined.update(raw)
    return combined.hexdigest()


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
    stamps: set[str | None] = set()
    if not isinstance(payload.get("rows"), list):
        raise ValueError(f"signal dataset structurally invalid: {source_key}")
    for row in _as_list(payload.get("rows")):
        if not isinstance(row, dict):
            raise ValueError(f"signal dataset malformed row: {source_key}")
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
        # Duplicates must not hide a second snapshot behind the same n/N.
        snapshot = row.get("snapshot_date")
        if snapshot is not None and not isinstance(snapshot, str):
            raise ValueError(f"invalid evidence snapshot date: {source_key}")
        stamps.add(snapshot)
        if len(stamps) > 1:
            raise ValueError(f"evidence source mixes snapshot dates: {source_key}")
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
        rows.append(
            (
                cohort,
                card,
                "inclusion_pct",
                round((numerator * 100.0) / denominator, 4),
                numerator,
                denominator,
                None,
                snapshot,
                source_key,
                None,
                None,
                None,
                None,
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


def _normalized_name(name: str) -> str:
    """Spelling-insensitive name key: case, accents and punctuation ignored.

    "Fire // Ice", "Fire/Ice" and a typographic-apostrophe variant of a name
    must aggregate as one card even without a catalog, or the singleton
    check is bypassed by respelling.
    """
    folded = name.strip().casefold()
    for source, target in (("æ", "ae"), ("ø", "o"), ("ð", "d"), ("þ", "th"), ("ß", "ss")):
        folded = folded.replace(source, target)
    decomposed = unicodedata.normalize("NFKD", folded)
    return "".join(char for char in decomposed if char.isalnum())


def _name_keys(names: list[str]) -> dict[str, str] | None:
    """Map each raw name to its aggregation key, front/back faces included.

    A bare front-face name ("Fire") aggregates with the full split name
    ("Fire // Ice", also spelled "Fire/Ice" or "Fire / Ice") when both
    appear in the same list: decklists name split/double-faced cards by
    their front face, and the single-slash spelling is the same full name,
    not a different card. Back-face names never
    fold -- a back face can also be an independent card ("Secret
    Rendezvous" beside "Joined Researchers // Secret Rendezvous" is two
    cards, verified in the captured Archidekt lists). A bare front face
    that could belong to two different full names in the list is
    unproven: None, so deck validation fails closed instead of guessing.
    """
    full_by_face: dict[str, set[str]] = {}
    for name in names:
        # Any slash run separates faces: "Fire // Ice", "Fire/Ice" and
        # "Fire / Ice" are one full name. Splitting only on "//" left the
        # single-slash spelling unrecognized, so "Fire" beside "Fire/Ice"
        # (no "//" form in the list) bypassed the singleton check.
        parts = [part.strip() for part in re.split(r"\s*/+\s*", name.strip()) if part.strip()]
        if len(parts) > 1:
            full_by_face.setdefault(_normalized_name(parts[0]), set()).add(_normalized_name(name))
    keys: dict[str, str] = {}
    for name in names:
        normalized = _normalized_name(name)
        if "/" in name:
            keys[name] = normalized
            continue
        candidates = full_by_face.get(normalized, set())
        if len(candidates) > 1:
            return None
        keys[name] = next(iter(candidates)) if candidates else normalized
    return keys


_CatalogEntry = tuple[str, str, str, str]


@dataclass(frozen=True)
class _Catalog:
    exact: dict[str, _CatalogEntry]
    normalized: dict[str, _CatalogEntry]


def _catalog_entry(catalog: _Catalog | None, name: str) -> _CatalogEntry | None:
    if catalog is None:
        return None
    return catalog.exact.get(name) or catalog.normalized.get(_normalized_name(name))


def _add_catalog_candidate(
    index: dict[str, _CatalogEntry], name: str, entry: _CatalogEntry
) -> None:
    existing = index.setdefault(name, entry)
    if existing != entry:
        # Keep the ambiguity even if a later record repeats a candidate.
        index[name] = ("", "", "", name)


def _validated_deck_cards(
    raw: object,
    *,
    expected_total: int,
    commander_in_cards: bool,
    catalog: _Catalog | None = None,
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
    parsed: list[tuple[str, int]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            return None
        name, quantity = entry.get("name"), entry.get("quantity")
        if (
            not isinstance(name, str)
            or not name.strip()
            or type(quantity) is not int
            or quantity <= 0
        ):
            return None
        parsed.append((name, quantity))
    # Without a catalog, aggregate by spelling-insensitive key with bare
    # face names folded into their full split name: "Fire", "Fire // Ice"
    # and "Fire/Ice" are one bucket, never three singleton bypasses.
    name_keys = _name_keys([name for name, _qty in parsed]) if catalog is None else {}
    if name_keys is None:
        return None  # ambiguous bare face beside two full names: unproven
    counts: Counter[str] = Counter()
    display: dict[str, str] = {}
    for name, quantity in parsed:
        # Aggregate by Oracle identity (canonical full name) when the
        # catalog resolves one, else by normalized spelling: alias,
        # front-face and case variants of one card must not bypass the
        # singleton check by splitting into separate name buckets.
        resolved = _catalog_entry(catalog, name)
        if resolved is not None and resolved[2]:
            key = resolved[3]
        elif resolved is not None:
            return None  # catalog present but identity ambiguous/unproven
        elif catalog is not None:
            return None  # catalog present but name does not resolve
        else:
            key = name_keys[name]
            # Prefer the full split spelling as the display name.
            if key not in display or "/" in name:
                display[key] = name.strip()
        counts[key] += quantity
    if sum(counts.values()) != expected_total:
        return None
    commander_entry = _catalog_entry(catalog, TAM_COMMANDER_NAME)
    if catalog is not None and (
        commander_entry is None or not commander_entry[2] or commander_entry[1] != "legal"
    ):
        return None
    commander_key = (
        commander_entry[3]
        if commander_entry is not None and commander_entry[2]
        else _normalized_name(TAM_COMMANDER_NAME)
    )
    if commander_in_cards:
        if counts.get(commander_key) != 1:
            return None
    elif commander_key in counts:
        return None
    if catalog is not None:
        # Oracle-bound attestation: every name must resolve in the local
        # catalog and be Commander-legal there. Without a catalog the deck
        # stays name-based and is labelled unattested, never legal-claimed.
        for name in counts:
            entry = _catalog_entry(catalog, name)
            if entry is None or entry[1] != "legal" or not entry[2]:
                return None
    basic_keys = {_normalized_name(basic) for basic in _BASIC_LANDS}
    if any(
        qty > 1
        and name not in _BASIC_LANDS
        and _normalized_name(name) not in basic_keys
        and not (
            catalog
            and "any number of cards named"
            in (_catalog_entry(catalog, name) or ("", "", "", ""))[0]
        )
        and not (catalog and _normalized_name(name) == "sevendwarves" and qty <= 7)
        for name, qty in counts.items()
    ):
        return None
    return [display.get(name, name) for name in counts if name != commander_key]


def _deck_fingerprint(
    raw: object,
    *,
    commander_in_cards: bool = True,
    catalog: _Catalog | None = None,
) -> str:
    """Recomputed canonical fingerprint over the aggregated quantity multiset.

    Split entries (Forest 49 + Forest 49) hash like Forest 98, and a curated
    99-card mainboard hashes like the same 100-card list including Tam, so
    the same deck from two sources deduplicates instead of double-counting.
    When a catalog resolves a name to an Oracle identity, the identity is
    hashed instead of the raw name, so alias/front-face spellings of one
    card cannot split one deck into two fingerprints. The declared hash in
    the dataset is never trusted.
    """
    parsed = [
        (entry.get("name"), entry.get("quantity"))
        for entry in _as_list(raw)
        if isinstance(entry, dict)
    ]
    names = [name for name, _qty in parsed if isinstance(name, str)]
    # Same spelling-insensitive aggregation as deck validation, so a
    # respelled copy of one list cannot split into two fingerprints.
    name_keys = _name_keys(names) or {name: _normalized_name(name) for name in names}
    counts: Counter[str] = Counter()
    for name, quantity in parsed:
        if isinstance(name, str) and type(quantity) is int:
            entry = _catalog_entry(catalog, name)
            identity = entry[2].lower() if entry is not None else ""
            counts[f"oracle:{identity}" if identity else f"name:{name_keys[name]}"] += quantity
    if not commander_in_cards:
        entry = _catalog_entry(catalog, TAM_COMMANDER_NAME)
        identity = entry[2].lower() if entry is not None else ""
        key = f"oracle:{identity}" if identity else f"name:{_normalized_name(TAM_COMMANDER_NAME)}"
        counts[key] += 1
    parts = [f"{name}x{qty}" for name, qty in sorted(counts.items())]
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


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
                    None,
                    None,
                    None,
                    None,
                )
            )
        summary[cohort] = {"decks": total, "cards": len(counts)}
    return summary


def _archidekt_cohorts(
    files: _Snapshot, catalog: _Catalog | None = None
) -> tuple[dict[str, list[list[str]]], dict[str, object]]:
    candidates: list[tuple[str, object, str, list[str]]] = []
    captured = rejected = 0
    collected_dates: set[str] = set()
    parts: list[int] = []
    expected: dict[str, object] = {}
    for name in files:
        if not name.startswith(_ARCHIDEKT + "_"):
            continue
        payload = _load(files, name)
        part = payload.get("part")
        if type(part) is not int or name != f"{_ARCHIDEKT}_{part}.json":
            raise ValueError(f"archidekt dataset part mismatch: {name}")
        parts.append(part)
        summary = payload.get("summary")
        if not isinstance(summary, dict) or not isinstance(summary.get("archidekt"), dict):
            raise ValueError("archidekt dataset manifest incomplete: summary attestation missing")
        if len(parts) > 1 and summary["archidekt"] != expected:
            raise ValueError("archidekt dataset has conflicting summaries")
        expected = summary["archidekt"]
        collected = payload.get("collected_on")
        if not isinstance(collected, str) or not collected:
            raise ValueError(f"archidekt dataset missing collection date: {name}")
        collected_dates.add(collected)
        decks = payload.get("decks")
        if not isinstance(decks, list) or not decks:
            raise ValueError(f"archidekt dataset part has no decks: {name}")
        for deck in decks:
            if not isinstance(deck, dict):
                raise ValueError(f"archidekt dataset part has malformed row: {name}")
            captured += 1
            bracket = deck.get("bracket_reported")
            label = str(bracket) if type(bracket) is int and 1 <= bracket <= 5 else "none"
            cards = _validated_deck_cards(
                deck.get("cards"),
                expected_total=100,
                commander_in_cards=True,
                catalog=catalog,
            )
            if (
                deck.get("valid_100") is not True
                or deck.get("valid") is not True
                or cards is None
                or deck.get("commander_category_cards") != [TAM_COMMANDER_NAME]
                or deck.get("not_legal_commander_archidekt") not in (None, [])
                or deck.get("singleton_violations") not in (None, [])
                or deck.get("banned_hits") not in (None, [])
                or deck.get("private") is True
                or deck.get("unlisted") is True
            ):
                rejected += 1
                continue
            candidates.append(
                (
                    _deck_fingerprint(deck.get("cards"), catalog=catalog),
                    deck.get("id"),
                    label,
                    cards,
                )
            )
    if parts and sorted(parts) != list(range(1, len(parts) + 1)):
        raise ValueError(f"archidekt dataset parts incomplete: {sorted(parts)}")
    if len(collected_dates) > 1:
        raise ValueError(f"archidekt dataset mixes collection dates: {sorted(collected_dates)}")
    # Two-pass dedup/quarantine: a conflicting bracket or a reused id with a
    # different list quarantines BOTH sides; the first list never survives in
    # the denominator. Exact duplicates keep one copy.
    by_fingerprint: dict[str, list[int]] = {}
    by_id: dict[object, list[int]] = {}
    for index, (fingerprint, deck_id, _label, _cards) in enumerate(candidates):
        by_fingerprint.setdefault(fingerprint, []).append(index)
        if deck_id is not None:
            by_id.setdefault(deck_id, []).append(index)
    # Transitive quarantine: candidates linked by fingerprint or id form one
    # component; a conflict anywhere in the component quarantines every
    # member, so a copy of a quarantined deck cannot survive in the
    # denominator under a different deck id.
    parent = list(range(len(candidates)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for indexes in (*by_fingerprint.values(), *by_id.values()):
        for other in indexes[1:]:
            parent[find(other)] = find(indexes[0])
    conflict_roots: set[int] = set()
    for indexes in by_fingerprint.values():
        if len({candidates[i][2] for i in indexes}) > 1:
            conflict_roots.add(find(indexes[0]))
    for indexes in by_id.values():
        if len({(candidates[i][0], candidates[i][2]) for i in indexes}) > 1:
            conflict_roots.add(find(indexes[0]))
    quarantined_indexes = {
        index for index in range(len(candidates)) if find(index) in conflict_roots
    }
    cohorts: dict[str, list[list[str]]] = {}
    seen_fingerprints: set[str] = set()
    duplicates = 0
    valid = 0
    duplicate_lineage: list[dict[str, object]] = []
    for index, (fingerprint, _deck_id, label, cards) in enumerate(candidates):
        if index in quarantined_indexes:
            continue
        if fingerprint in seen_fingerprints:
            duplicates += 1
            duplicate_lineage.append(
                {"fingerprint": fingerprint, "deck_id": _deck_id, "bracket": label}
            )
            continue
        seen_fingerprints.add(fingerprint)
        valid += 1
        cohorts.setdefault(f"tam:archidekt_bracket:{label}", []).append(cards)
    # A declared summary is an attestation: a missing part file must fail
    # loudly instead of silently replacing full evidence with a subset.
    detail = expected.get("detail_captured")
    if parts and type(detail) is not int:
        # Without the declared summary a missing trailing part is
        # indistinguishable from a complete snapshot; fail closed instead
        # of replacing full evidence with a subset.
        raise ValueError("archidekt dataset manifest incomplete: summary attestation missing")
    if type(detail) is int and detail != captured:
        raise ValueError(
            f"archidekt dataset incomplete: summary says {detail} captured, found {captured}"
        )
    declared_valid = expected.get("valid")
    if type(declared_valid) is int and declared_valid != valid + duplicates:
        raise ValueError(
            f"archidekt dataset mismatch: summary says {declared_valid} valid, "
            f"validated {valid + duplicates}"
        )
    return cohorts, {
        "captured": captured,
        "valid_unique": valid,
        "duplicates_dropped": duplicates,
        "duplicate_lineage": duplicate_lineage,
        "quarantined_conflicts": len(quarantined_indexes),
        "rejected_invalid": rejected,
        "metadata_decks_seen": expected.get("metadata_decks_seen"),
        "classification": (
            "author-declared bracket, captured sample (not owner-verified); "
            + ("oracle-attested" if catalog is not None else "name-based, oracle-unattested")
        ),
        "snapshot": collected_dates.pop() if len(collected_dates) == 1 else None,
    }


def _curated_cohorts(
    payload: dict[str, object], catalog: _Catalog | None = None
) -> tuple[dict[str, list[list[str]]], list[list[str]], dict[str, object]]:
    # fingerprint -> (bracket label or None for tournament, cards)
    if not isinstance(payload.get("curated_references"), list):
        raise ValueError("curated dataset structurally invalid: curated_references")
    entries: dict[str, list[tuple[str | None, list[str], str]]] = {}
    for reference in _as_list(payload.get("curated_references")):
        if not isinstance(reference, dict) or reference.get("complete") is not True:
            continue
        bracket = reference.get("source_reported_bracket")
        if type(bracket) is not int or not 1 <= bracket <= 5:
            continue
        if reference.get("commander") != TAM_COMMANDER_NAME:
            continue
        cards = _validated_deck_cards(
            reference.get("cards"),
            expected_total=99,
            commander_in_cards=False,
            catalog=catalog,
        )
        if cards is None:
            continue
        fingerprint = _deck_fingerprint(
            reference.get("cards"), commander_in_cards=False, catalog=catalog
        )
        entries.setdefault(fingerprint, []).append(
            (
                str(bracket),
                cards,
                str(reference.get("id") or reference.get("source_url") or "curated"),
            )
        )
    topdeck = payload.get("topdeck_tournament_decks")
    if isinstance(topdeck, dict):
        for deck in _as_list(topdeck.get("tam_tournament_decks")):
            if not isinstance(deck, dict) or deck.get("complete") is not True:
                continue
            if deck.get("commander") != TAM_COMMANDER_NAME:
                continue
            cards = _validated_deck_cards(
                deck.get("cards"),
                expected_total=100,
                commander_in_cards=True,
                catalog=catalog,
            )
            if cards is None:
                continue
            fingerprint = _deck_fingerprint(deck.get("cards"), catalog=catalog)
            entries.setdefault(fingerprint, []).append(
                (None, cards, str(deck.get("id") or "topdeck"))
            )
    curated: dict[str, list[list[str]]] = {}
    tournament: list[list[str]] = []
    duplicates = quarantined = 0
    lineage: list[dict[str, object]] = []
    for fingerprint, group in entries.items():
        labels = {label for label, _cards, _src in group if label is not None}
        tournament_entries = [item for item in group if item[0] is None]
        curated_entries = [item for item in group if item[0] is not None]
        conflict = len(labels) > 1
        if conflict:
            # Conflicting bracket claims quarantine the curated sides only:
            # a tournament attribution carries no bracket and stays valid.
            quarantined += len(curated_entries)
        # Retained copies: one curated (unless quarantined) plus one
        # tournament. Only copies beyond the retained kinds are dropped;
        # a list kept in both cohorts dropped nothing.
        retained = (1 if curated_entries and not conflict else 0) + (1 if tournament_entries else 0)
        accounted = retained + (len(curated_entries) if conflict else 0)
        if len(group) > 1:
            # Identical list from several sources: counted once per cohort
            # kind, but every source attribution stays in the lineage.
            lineage.append(
                {
                    "fingerprint": fingerprint,
                    "sources": sorted({src for _l, _c, src in group}),
                    "brackets": sorted(labels),
                    "tournament": bool(tournament_entries),
                    "curated_quarantined": conflict,
                }
            )
            duplicates += len(group) - accounted
        cards = group[0][1]
        if labels and not conflict:
            curated.setdefault(f"tam:curated_bracket:{next(iter(labels))}", []).append(cards)
        if tournament_entries:
            tournament.append(cards)
    return (
        curated,
        tournament,
        {
            "duplicates_dropped": duplicates,
            "quarantined_conflicts": quarantined,
            "duplicate_lineage": lineage,
        },
    )


def _bracket_label(value: object) -> str | None:
    # A guide can report several brackets ([2, 3, 4]); keep them all instead
    # of collapsing the relation to no bracket.
    if type(value) is int and 1 <= value <= 5:
        return str(value)
    if isinstance(value, list):
        labels = [str(item) for item in value if type(item) is int and 1 <= item <= 5]
        return ",".join(labels) if labels else None
    return None


_GUIDE_METRICS = {
    "recommended": "guide_recommendation",
    "conditional": "guide_conditional",
    "mention": "guide_mention",
    "recommended_cut": "guide_recommended_cut",
}


def _guide_rows(
    files: _Snapshot, rows: list[_Row], catalog: _Catalog | None = None
) -> dict[str, dict[str, object]]:
    """All attributed guide relations, each kind its own metric, never n/N.

    The dataset manifest is fixed: parts 1 and 2, one retrieved_at, declared
    sources. A missing part fails before any write instead of replacing full
    evidence with a subset. Every relation row is preserved with its context
    (source, bracket, url, oracle identity); rows without a resolved Oracle
    identity stay explicitly unassigned and are never bound by name.
    Positive rows alone are not promotion authority (#2254).
    """
    summary: dict[str, dict[str, object]] = {}
    seen: set[tuple[object, ...]] = set()
    parts: list[int] = []
    retrieved_dates: set[str] = set()
    recommended_cards: dict[str, set[str]] = {}
    oracle_names: dict[str, str] = {}
    name_oracle_ids: dict[str, str] = {}
    for name in files:
        if not name.startswith(_GUIDES + "_"):
            continue
        payload = _load(files, name)
        part = payload.get("part")
        if (
            type(part) is not int
            or name != f"{_GUIDES}_{part}.json"
            or payload.get("schema") != "tam-guide-evidence-1"
        ):
            raise ValueError(f"guide evidence part missing manifest fields: {name}")
        parts.append(part)
        retrieved = payload.get("retrieved_at")
        if not isinstance(retrieved, str) or not retrieved:
            raise ValueError(f"guide evidence part missing retrieved_at: {name}")
        retrieved_dates.add(retrieved)
        sources = _as_list(payload.get("sources"))
        declared_sources = {
            entry["id"]
            for entry in sources
            if isinstance(entry, dict) and isinstance(entry.get("id"), str) and entry["id"]
        }
        if not declared_sources or len(declared_sources) != len(sources):
            raise ValueError(f"invalid guide source manifest: {name}")
        recommendations = payload.get("recommendations")
        if not isinstance(recommendations, list) or not recommendations:
            raise ValueError(f"guide evidence part has no recommendations: {name}")
        for row in recommendations:
            if not isinstance(row, dict):
                raise ValueError(f"guide evidence row malformed in {name}")
            kind = row.get("kind")
            metric = _GUIDE_METRICS.get(kind) if isinstance(kind, str) else None
            card = row.get("card")
            source = row.get("source")
            url = row.get("url")
            if (
                metric is None
                or not isinstance(card, str)
                or not card
                or card == TAM_COMMANDER_NAME
                or not isinstance(source, str)
                or not source
                or source not in declared_sources
                or not isinstance(url, str)
                or not url.startswith("http")
            ):
                raise ValueError(f"guide evidence row unattributed in {name}")
            oracle_id = row.get("oracle_id")
            attested = False
            if isinstance(oracle_id, str) and oracle_id:
                try:
                    # UUIDs compare and store lowercase: an uppercase
                    # spelling of the correct identity is the same identity.
                    oracle_id = str(uuid.UUID(oracle_id))
                except ValueError as error:
                    raise ValueError(
                        f"guide evidence oracle_id not a UUID in {name}: {card!r}"
                    ) from error
                canonical_value = row.get("canonical")
                canonical = canonical_value if isinstance(canonical_value, str) else card
                known_name = oracle_names.setdefault(oracle_id, canonical)
                if known_name != canonical:
                    raise ValueError(
                        f"guide evidence oracle_id {oracle_id} bound to two cards: "
                        f"{known_name!r} and {canonical!r}"
                    )
                known_id = name_oracle_ids.setdefault(canonical, oracle_id)
                if known_id != oracle_id:
                    raise ValueError(f"guide evidence card {canonical!r} bound to two oracle_ids")
                if catalog is not None:
                    # Neither the declared canonical name nor the UUID can
                    # override the card that the source actually named.
                    if any(
                        entry is None or entry[2] != oracle_id
                        for entry in (
                            _catalog_entry(catalog, card),
                            _catalog_entry(catalog, canonical),
                        )
                    ):
                        raise ValueError(
                            f"guide evidence oracle_id for {card!r} (canonical {canonical!r}) "
                            "not attested by the local catalog"
                        )
                    attested = True
            # Without a catalog (absent or partial) a declared UUID stays
            # unattested: the relation is kept, but its identity is stored
            # unassigned and counted as unresolved, never as resolved.
            resolved = (
                attested
                and row.get("name_status") in (None, "exact")
                and row.get("legalities_commander") in (None, "legal")
            )
            bracket = row.get("bracket_reported")
            context = (
                source,
                card,
                metric,
                _bracket_label(bracket),
                url,
                oracle_id if resolved else "",
                row.get("role") if isinstance(row.get("role"), str) else None,
                row.get("condition") if isinstance(row.get("condition"), str) else None,
            )
            if context in seen:
                continue
            seen.add(context)
            cohort = f"tam:guide:{source}"
            rows.append(
                (
                    cohort,
                    card,
                    metric,
                    None,
                    None,
                    None,
                    url,
                    retrieved,
                    name,
                    oracle_id if resolved else "",
                    _bracket_label(bracket),
                    row.get("role") if isinstance(row.get("role"), str) else None,
                    row.get("condition") if isinstance(row.get("condition"), str) else None,
                )
            )
            summary_entry = summary.setdefault(
                cohort,
                {
                    "recommended_cards": 0,
                    "relations": {},
                    "unresolved_identity": 0,
                    "unattested_identity": 0,
                },
            )
            if isinstance(oracle_id, str) and oracle_id and not attested:
                unattested = summary_entry["unattested_identity"]
                summary_entry["unattested_identity"] = (
                    unattested if type(unattested) is int else 0
                ) + 1
            relations = summary_entry["relations"]
            if isinstance(relations, dict):
                relations[metric] = int(relations.get(metric, 0)) + 1
            if metric == "guide_recommendation":
                recommended_cards.setdefault(cohort, set()).add(card)
                if not resolved:
                    unresolved = summary_entry["unresolved_identity"]
                    summary_entry["unresolved_identity"] = (
                        unresolved if type(unresolved) is int else 0
                    ) + 1
    if sorted(parts) != [1, 2]:
        raise ValueError(f"guide evidence manifest incomplete: parts {sorted(parts)}, need [1, 2]")
    if len(retrieved_dates) > 1:
        raise ValueError(f"guide evidence mixes retrieved_at dates: {sorted(retrieved_dates)}")
    for cohort, cards in recommended_cards.items():
        summary[cohort]["recommended_cards"] = len(cards)
    return summary


def _oracle_catalog(store: StudioStore) -> _Catalog | None:
    """Index catalog names; empty identity denotes an ambiguous match.

    A partial catalog does not attest legality. Exact canonical names
    take precedence over face aliases, then normalized spellings. Keep
    exact and normalized keys separate so a fallback cannot overwrite a
    literal name. More than one identity in any key is never attestation.
    """
    try:
        rows = store.connection.execute(
            "SELECT name, oracle_text, commander_legality, oracle_id FROM scryfall_card "
            "WHERE NOT (layout IN ('front_card', 'reversible_card') "
            "AND commander_legality = 'not_legal')"
        ).fetchall()
    except Exception:
        return None
    if len(rows) < 1000:
        return None
    exact: dict[str, _CatalogEntry] = {}
    fronts: dict[str, set[str]] = {}
    for name, oracle_text, legality, oracle_id in rows:
        if isinstance(name, str):
            identity = oracle_id.lower() if isinstance(oracle_id, str) else ""
            _add_catalog_candidate(
                exact,
                name,
                (
                    oracle_text if isinstance(oracle_text, str) else "",
                    legality if isinstance(legality, str) else "",
                    identity,
                    name,
                ),
            )
            fronts.setdefault(name.split(" // ")[0], set()).add(name)
    for front, full_names in fronts.items():
        if front not in exact:
            for name in full_names:
                _add_catalog_candidate(exact, front, exact[name])
    normalized: dict[str, _CatalogEntry] = {}
    for name, entry in exact.items():
        _add_catalog_candidate(normalized, _normalized_name(name), entry)
    return _Catalog(exact, normalized) if exact else None


def _check_source_identity(store: StudioStore, key: str, digest: str, snapshot: str | None) -> str:
    """Reject a historical lock with a different title, digest, date or class."""
    source_id = "src:" + digest[:16]
    prior = store.connection.execute(
        "SELECT title, sha256, snapshot_date, data_class FROM source WHERE source_id = ?",
        (source_id,),
    ).fetchone()
    if prior is not None and tuple(prior) != (
        key,
        digest,
        snapshot,
        DataClass.ORIGINAL_SOURCE.value,
    ):
        raise ValueError("conflicting evidence source identity")
    return source_id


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
    files = _snapshot(folder)
    catalog = _oracle_catalog(store)

    rows: list[_Row] = []
    cohorts_summary: dict[str, object] = {}
    # Cohorts this import carries and therefore replaces, even when every
    # deck/row of a carried cohort is excluded: stale rows of a carried
    # cohort must never survive as current evidence. Families the folder
    # does not bring are not carried and stay untouched.
    carried: set[str] = set()
    carried_prefixes: list[str] = []

    for bracket in (2, 3, 4, 5):
        name = f"tam_bracket_signals_b{bracket}.json"
        if name in files:
            payload = _load(files, name)
            declared = payload.get("bracket")
            if declared is not None and declared != bracket:
                raise ValueError(f"{name} declares bracket {declared!r}, expected {bracket}")
            carried.add(f"tam:edhrec_bracket:{bracket}")
            cohorts_summary[f"tam:edhrec_bracket:{bracket}"] = _signal_rows(
                payload, f"tam:edhrec_bracket:{bracket}", name, rows
            )
    if "tam_card_signals.json" in files:
        overall = _load(files, "tam_card_signals.json")
        carried.add("tam:edhrec_overall")
        cohorts_summary["tam:edhrec_overall"] = _signal_rows(
            overall, "tam:edhrec_overall", "tam_card_signals.json", rows
        )

    if any(name.startswith(_ARCHIDEKT + "_") for name in files):
        carried.update(
            f"tam:archidekt_bracket:{label}" for label in ("1", "2", "3", "4", "5", "none")
        )
    archidekt, archidekt_counts = _archidekt_cohorts(files, catalog)
    archidekt_snapshot = archidekt_counts.get("snapshot")
    cohorts_summary.update(
        _deck_inclusion_rows(
            archidekt,
            archidekt_snapshot if isinstance(archidekt_snapshot, str) else None,
            "tam_archidekt_decks",
            rows,
        )
    )

    curated_payload = (
        _load(files, "tam_curated_references.json")
        if "tam_curated_references.json" in files
        else None
    )
    curated_counts: dict[str, object] = {}
    if curated_payload is not None:
        carried.update(f"tam:curated_bracket:{label}" for label in ("1", "2", "3", "4", "5"))
        carried.add("tam:topdeck_tournament")
        curated, tournament, curated_counts = _curated_cohorts(curated_payload, catalog)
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

    if any(name.startswith(_GUIDES + "_") for name in files):
        # A guide source that vanished from the dataset is replaced too.
        carried_prefixes.append("tam:guide:")
        cohorts_summary.update(_guide_rows(files, rows, catalog))
    for cohort in sorted(carried):
        if cohort not in cohorts_summary and (
            cohort.startswith("tam:archidekt_bracket:")
            or cohort.startswith("tam:curated_bracket:")
            or cohort == "tam:topdeck_tournament"
        ):
            cohorts_summary[cohort] = {"decks": 0, "cards": 0}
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
                    "not large-pod suitability, no deck denominator; "
                    + ("oracle-attested" if catalog is not None else "oracle-unattested")
                )

    if not carried and not carried_prefixes:
        raise ValueError(f"no TAM evidence datasets found in {folder}")

    # register_source keys by digest prefix, not by title. A collision must not
    # silently reuse a different file's attribution or revise a historical lock.
    digests: dict[str, str] = {}
    seen_ids: set[str] = set()
    for row in rows:
        day, key = row[7], row[8]
        if key in digests:
            continue
        digest = _source_digest(files, key)
        source_id = _check_source_identity(store, key, digest, day)
        if source_id in seen_ids:
            raise ValueError("conflicting evidence source identity")
        seen_ids.add(source_id)
        digests[key] = digest

    source_ids: dict[str, str] = {}
    present_cohorts = sorted({row[0] for row in rows} | set(cohorts_summary) | carried)
    with _bound_import(store, commander_name), store.connection as db:
        for cohort in present_cohorts:
            db.execute(
                "DELETE FROM observation WHERE data_class = ? AND cohort = ?",
                (EVIDENCE_DATA_CLASS, cohort),
            )
        for prefix in carried_prefixes:
            db.execute(
                "DELETE FROM observation WHERE data_class = ? AND cohort LIKE ?",
                (EVIDENCE_DATA_CLASS, prefix + "%"),
            )
        for (
            cohort,
            card,
            metric,
            value,
            numerator,
            denominator,
            url,
            snapshot,
            key,
            oracle_id,
            bracket_reported,
            role,
            condition,
        ) in rows:
            if key not in source_ids:
                # The cohort DELETEs above hold the main database's writer lock.
                # A concurrent importer could have claimed the digest since
                # preflight. Recheck before INSERT OR IGNORE can reuse it or
                # fill a missing date; a mismatch rolls back the replacements.
                _check_source_identity(store, key, digests[key], snapshot)
                source_ids[key] = store.register_source(
                    data_class=DataClass.ORIGINAL_SOURCE,
                    title=key,
                    sha256=digests[key],
                    snapshot_date=snapshot,
                )
            if oracle_id is None:
                entry = _catalog_entry(catalog, card)
                if entry is not None:
                    oracle_id = entry[2]
                    if not oracle_id:
                        # Keep the observed cohort size, not a count that
                        # cannot be attributed to an unambiguous card.
                        value = numerator = None
            card_id = (
                None
                if oracle_id == ""
                else store.card_id_by_oracle_or_name(oracle_id, card if oracle_id is None else None)
            )
            # Known Oracle identities stay known even for unowned cards.
            stored_oracle_id = oracle_id.lower() if oracle_id else None
            db.execute(
                "INSERT INTO observation(card_id, card_name, metric, cohort, value, "
                "numerator, denominator, data_class, url, snapshot, source_id, "
                "oracle_id, bracket_reported, role, condition) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
                    stored_oracle_id,
                    bracket_reported,
                    role,
                    condition,
                ),
            )

    return {
        "commander": commander_name,
        "data_class": EVIDENCE_DATA_CLASS,
        "observations_written": len(rows),
        "archidekt": archidekt_counts,
        "curated": curated_counts if curated_payload is not None else None,
        "oracle_attested": catalog is not None,
        "cohorts": cohorts_summary,
    }
