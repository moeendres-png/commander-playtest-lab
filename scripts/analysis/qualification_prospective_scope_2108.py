"""Read-only qualification readiness. Never emits cases, blind packets, seals or receipts."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import sys
import uuid
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from scripts.analysis import card_pool_filter_2108 as cpf
from scripts.analysis import first_read_2108 as first
from scripts.analysis import qualification_kit_2108 as qk
from scripts.analysis import qualification_readiness_2108 as qr

CATALOG = {
    "provider": "Scryfall",
    "bulk_id": "27bf3214-1271-490b-bdfe-c0be6c23d02e",
    "updated_at": "2026-12-18T10:01:59.986Z",
    "url": "https://data.scryfall.io/oracle-cards/oracle-cards-20261218100159.jsonl.gz",
    "size": 25_580_519,
    "sha256": "c34d0cf4bb5761c6d858761a401763896a07fdd22389cccbd310b4864724ffac",
}
DECKS = cpf.COMMANDER_CONFIGS
SAFE_HEX = re.compile(r"[0-9a-f]{64}\Z")
# Date-pinned: each new prospective round needs a re-pin of this date (and CATALOG above).
RUN_ID = re.compile(r"cpl-2108-prospective-20261218-[0-9a-f]{24}\Z")
PRIVATE_FILES = {
    "chulane_scope_sha256": "chulane-scope.json",
    "tam_scope_sha256": "tam-scope.json",
    "exposure_sha256": "exposure.json",
}
EXPOSURE_GROUPS = {
    "historic_working_before_run1",
    "run1",
    "run2",
    "other_preexisting",
    "current_reservations",
}
# Historical floors documented on Main in qualification_readiness_2108_20261217.md
# and qualification_run1_diagnostic_2108_20261218.md, plus the 48 documented Run-2 cases.
PUBLIC_BASELINE = {
    "public_studio_snapshot": 6687,
    "public_tam_c3_c4_controls": 24,
    "public_direct_lands_batches_1a_1d": 122,
    "public_direct_lands_other_trials": 125,
    "public_calibration_json_ids": 48,
    "public_calibration_unresolved_names": 0,
    "total_public_unique_ids": 6750,
}
SOURCE_EVIDENCE_GROUPS = {
    "historic_wheel",
    "historic_tam51",
    "run1",
    "run2",
    "current_reservations",
    "other_exposure_review",
}
MAX_PRIVATE_BYTES = 16 * 1024 * 1024


class Stop(ValueError):
    """Use static messages only: private rows and file paths are never displayed."""


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _object(raw: bytes, keys: set[str], label: str) -> dict:
    def strict_pairs(pairs: list[tuple]) -> dict:
        obj: dict = {}
        for k, v in pairs:
            if k in obj:
                raise Stop(f"duplicate JSON key in {label}")
            obj[k] = v
        return obj

    def no_constant(_token: str) -> None:
        raise Stop(f"invalid JSON number in {label}")

    try:
        canonical = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=strict_pairs,
            parse_constant=no_constant,
        )
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise Stop(f"invalid JSON in {label}") from None
    if not isinstance(canonical, dict) or set(canonical) != keys:
        raise Stop(f"incorrect schema fields in {label}")
    return canonical


def _pin(value: object) -> str:
    if not isinstance(value, str) or not SAFE_HEX.fullmatch(value):
        raise Stop("missing or malformed independently supplied SHA-256")
    return value


def _trusted_bytes(root: Path, filename: str, pin: str) -> bytes:
    verified = _pin(pin)
    target = root / filename
    if target.is_symlink() or not target.is_file() or target.stat().st_size > MAX_PRIVATE_BYTES:
        raise Stop(f"missing or unsafe file: {filename}")
    with target.open("rb") as handle:
        raw = handle.read(MAX_PRIVATE_BYTES + 1)
    if len(raw) > MAX_PRIVATE_BYTES or _digest(raw) != verified:
        raise Stop(f"same-byte proof failed: {filename}")
    return raw


def _canonical_ids(value: object, label: str) -> set[str]:
    if not isinstance(value, list):
        raise Stop(f"expected Oracle ID array in {label}")
    out: set[str] = set()
    for item in value:
        try:
            valid = isinstance(item, str) and str(uuid.UUID(item)) == item
        except ValueError:
            valid = False
        if not valid or item in out:
            raise Stop(f"invalid or duplicate canonical Oracle ID in {label}")
        out.add(item)
    return out


def _scopes(
    root: Path, pin: str, expected_run_id: str
) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    if root.is_symlink() or not root.is_dir():
        raise Stop("private intake must be a real directory")
    required = {
        "schema",
        "run_id",
        "catalog_sha256",
        "scope_authority_ref",
        "exposure_authority_ref",
        *PRIVATE_FILES,
    }
    i = _object(_trusted_bytes(root, "prospective-intake.json", pin), required, "intake")
    if (
        not RUN_ID.fullmatch(expected_run_id)
        or i["schema"] != "cpl.qualification.prospective_intake.v1"
        or i["run_id"] != expected_run_id
    ):
        raise Stop("wrong prospective run identity")
    if i["catalog_sha256"] != CATALOG["sha256"]:
        raise Stop("intake is for a different Oracle snapshot")
    for field in ("scope_authority_ref", "exposure_authority_ref"):
        if not isinstance(i[field], str) or not 1 <= len(i[field].strip()) <= 250:
            raise Stop("missing scope or exposure authority reference")
    scopes: dict[str, set[str]] = {}
    for deck in DECKS:
        field = f"{deck}_scope_sha256"
        obj = _object(
            _trusted_bytes(root, PRIVATE_FILES[field], i[field]),
            {"schema", "commander", "oracle_ids"},
            f"{deck} scope",
        )
        if obj["schema"] != "cpl.qualification.approved_scope.v1" or obj["commander"] != deck:
            raise Stop("approved-scope schema or commander mismatch")
        ids = _canonical_ids(obj["oracle_ids"], f"{deck} scope")
        if not ids:
            raise Stop("approved scope is empty")
        scopes[deck] = ids
    exp = _object(
        _trusted_bytes(root, PRIVATE_FILES["exposure_sha256"], i["exposure_sha256"]),
        {"schema", "source_pins", *EXPOSURE_GROUPS},
        "exposure",
    )
    if exp["schema"] != "cpl.qualification.exposure_union.v1":
        raise Stop("unexpected exposure-union schema")
    source_pins = exp["source_pins"]
    if not isinstance(source_pins, dict) or set(source_pins) != SOURCE_EVIDENCE_GROUPS:
        raise Stop("private source coverage matrix is incomplete")
    for value in source_pins.values():
        _pin(value)
    if len(set(source_pins.values())) != len(source_pins):
        raise Stop("distinct source proofs must not share a digest")
    exposure = {name: _canonical_ids(exp[name], name) for name in EXPOSURE_GROUPS}
    if (
        len(exposure["run1"]) != 63
        or len(exposure["run2"]) != 48
        or len(exposure["historic_working_before_run1"]) < 3299
    ):
        raise Stop("known historical exposure records are incomplete")
    return scopes, exposure


def _checked_exclusion_union(known, exposure: dict[str, set[str]]) -> set[str]:
    historical = set(known.public_ids) | exposure["historic_working_before_run1"]
    r1, r2 = exposure["run1"], exposure["run2"]
    if len(historical) < 9111 or (historical & (r1 | r2)) or (r1 & r2):
        raise Stop("known historical floor or original Run 1 / Run 2 disjointness differs")
    return historical | set().union(*exposure.values()) | {qr.CARPET_OF_FLOWERS_OID}


def _eligible(card: Mapping, deck: str) -> str | None:
    legal = card.get("legalities")
    colors = card.get("color_identity")
    if (
        not isinstance(legal, Mapping)
        or legal.get("commander") != "legal"
        or not isinstance(colors, list)
        or not all(isinstance(c, str) and c in "WUBRG" and len(c) == 1 for c in colors)
        or len(set(colors)) != len(colors)
        or not set(colors) <= DECKS[deck].color_identity
        or card.get("oracle_id") == DECKS[deck].oracle_id
        or not cpf.has_deck_front(card)
        or not cpf.is_playable_paper_printing(card)
    ):
        return None
    type_line = card.get("type_line")
    if not isinstance(type_line, str) or not type_line:
        return None
    front, *other_faces = cpf._face_type_sets(type_line)
    if "land" not in front:
        return (
            "land_back_face_boundary" if any("land" in face for face in other_faces) else "nonland"
        )
    if "basic" in front:
        return "basic_land"
    return "nonbasic_land"


def _catalog(path: Path) -> dict:
    if (
        path.is_symlink()
        or not path.is_file()
        or path.suffix != ".gz"
        or path.stat().st_size != CATALOG["size"]
    ):
        raise Stop("wrong Oracle file type or length")
    with path.open("rb") as handle:
        raw = handle.read(CATALOG["size"] + 1)
    if len(raw) != CATALOG["size"] or _digest(raw) != CATALOG["sha256"]:
        raise Stop("wrong Oracle snapshot digest")
    # Parse the exact in-memory byte snapshot that was pinned, never a reopened path.
    cards = {}
    with gzip.open(io.BytesIO(raw), "rt", encoding="utf-8") as handle:
        for line in handle:
            item = json.loads(line)
            for oid in _canonical_ids([item.get("oracle_id")], "Oracle catalog"):
                if oid in cards:
                    raise Stop("duplicate Oracle identity in catalog")
                cards[oid] = item
    if len(cards) != 39_415:
        raise Stop("Oracle snapshot did not load at the verified size")
    return cards


def _eligible_counts(
    cards: dict, scopes: dict[str, set[str]], excluded_ids: set[str], run_id: str
) -> dict:
    available: dict[str, dict[str, list[str]]] = {}
    diagnostics: dict[str, dict] = {}
    for deck, ids in scopes.items():
        counts: Counter = Counter()
        by_stratum = {c: [] for c in first.CLASSES}
        for oid in ids:
            if oid in excluded_ids:
                counts["already_exposed_or_reserved"] += 1
                continue
            card = cards.get(oid)
            if card is None:
                counts["unknown_current_oracle"] += 1
                continue
            lane = _eligible(card, deck)
            if lane is None:
                counts["not_confirmed_current_legal_paper_for_commander"] += 1
                continue
            counts[lane] += 1
            if lane == "nonland":
                by_stratum[qk._classify_nonland_stratum(card)].append(oid)
        available[deck] = by_stratum
        diagnostics[deck] = {
            "scope_size": len(ids),
            "counts": dict(counts),
            "nonland_strata": {k: len(v) for k, v in by_stratum.items()},
        }

    # Allocate 8 per class per commander; prefer disjoint cases then exact stable existing seed rule.
    # The only report is aggregate: no alias, card name, case list, enrollment, or custody decision.
    selected: dict[str, dict[str, list[str]]] = {d: {} for d in DECKS}
    common = scopes["chulane"] & scopes["tam"]
    used: set[str] = set()
    for deck in DECKS:
        for cls, options in available[deck].items():
            options = sorted(
                set(options) - used,
                key=lambda oid: (
                    oid in common,
                    _digest(f"{run_id}:select:{deck}:{oid}".encode()),
                    oid,
                ),
            )
            chosen = options[:8]
            selected[deck][cls] = chosen
            used.update(chosen)
    ready = all(len(cases) == 8 for rows in selected.values() for cases in rows.values())
    return {
        "counts": diagnostics,
        "nonland_48_stratified_available": ready,
        "tam_at_least_15_fresh_approved_real_nonbasic_candidates": diagnostics["tam"]["counts"].get(
            "nonbasic_land", 0
        )
        >= 15,
        "chulane_land_not_covered_by_this_kit": True,
        "cases_selected_or_reserved": 0,
        "kit_generated": False,
        "output_has_no_ids": True,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oracle", type=Path, required=True)
    parser.add_argument("--intake-root", type=Path)
    parser.add_argument("--trusted-intake-sha256")
    parser.add_argument("--expected-run-id")
    args = parser.parse_args(argv)
    try:
        parts = (args.intake_root, args.trusted_intake_sha256, args.expected_run_id)
        if any(value is not None for value in parts) and not all(parts):
            raise Stop("private planning requires all three independently provided intake options")
        if all(parts):
            scopes, private_exps = _scopes(
                args.intake_root, args.trusted_intake_sha256, args.expected_run_id
            )
        cards = _catalog(args.oracle)
        known = qr.collect_exposed_oracle_ids(oracle_cards=cards)
        if any(known.breakdown.get(key) != value for key, value in PUBLIC_BASELINE.items()):
            raise Stop("known public exclusions do not match the reviewed project baseline")
        counts = {
            d: dict(
                Counter(lane for card in cards.values() if (lane := _eligible(card, d)) is not None)
            )
            for d in DECKS
        }
        report = {
            "status": "CATALOG_PINNED_INTAKE_NOT_REGISTERED",
            "approved_scope_bytes_match_pin": False,
            "custody_or_isolation_verified": False,
            "release_authorized": False,
            "new_ratings": 0,
            "oracle": CATALOG,
            "unique_oracle_ids": len(cards),
            "public_printing_legal_counts_not_pool": counts,
            "known_project_public_exclusions": known.breakdown,
            "minimums": {
                "nonland_total": qk.TRACK1_TOTAL_REQUIRED,
                "nonland_panel_size": qk.TRACK1_PANEL_SIZE,
                "tam_holdout_total": qk.TRACK2_HOLDOUT_REQUIRED,
                "tam_holdout_min_aligned": qk.TRACK2_HOLDOUT_PASS_MIN,
            },
        }
        if all(parts):
            report["status"] = "PINNED_INTAKE_ANALYZED_NOT_ADMITTED"
            report["approved_scope_bytes_match_pin"] = True
            report["prospective_readiness"] = _eligible_counts(
                cards,
                scopes,
                _checked_exclusion_union(known, private_exps),
                args.expected_run_id,
            )
    except Stop as exc:
        print(json.dumps({"status": "STOP", "reason": str(exc), "release_authorized": False}))
        return 2
    except (ValueError, KeyError, TypeError, OSError):
        print(
            json.dumps(
                {
                    "status": "STOP",
                    "reason": "invalid or unreadable evidence",
                    "release_authorized": False,
                }
            )
        )
        return 2
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
