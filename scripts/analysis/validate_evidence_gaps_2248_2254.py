#!/usr/bin/env python3
"""Validate the curated #2248/#2254 evidence-gap register.

Research only: this validator never imports data into Studio, activates a
ranking, or treats missing evidence as a measured zero.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

STATUSES = {
    "source_missing",
    "sample_too_small",
    "not_loaded",
    "not_displayed",
    "measured_zero",
    "recorded",
    "excluded",
    "mixed_plan",
    "theory_list",
    "duplicate",
    "unknown",
}
ROW_TYPES = {"cohort", "deck", "card_evidence_summary", "guide", "combo", "price"}
BRACKETS = {"B3", "B4", "B5", None}
SOURCES = {"archidekt", "edhrec", "playgroup", "guide", "tournament", "other", "cardmarket", "scryfall"}
# Only sources that can, in principle, supply a deck denominator for a
# commander/decktype/bracket slice. Playgroup exposes no such card slice,
# guides are not denominators, and price sources are not usage evidence.
DENOMINATOR_SOURCES = {"archidekt", "edhrec", "tournament"}
NO_COUNT_STATUSES = {"source_missing", "not_loaded", "not_displayed", "unknown"}
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
EXPECTED_FILES = {
    "docs/analysis-reports/evidence-gaps-2248-2254-20261214/README.md",
    "docs/analysis-reports/evidence-gaps-2248-2254-20261214/register.jsonl",
    "scripts/analysis/validate_evidence_gaps_2248_2254.py",
    "tests/unit/test_validate_evidence_gaps_2248_2254.py",
}
EXPECTED_SOURCE_IDS = {
    "issue_2248",
    "issue_2254",
    "pr_2407_hold",
    "usage_gaps_report",
    "deck_plan_ledger_2407",
    "tam_curated_references",
    "playgroup_openapi",
    "playgroup_legal",
    "tam_tournament_index",
    "chulane_tournament_index",
    "deckcheck_chulane_yzg9ngd",
    "deckcheck_chulane_d6em5jv",
    "edhtuner_chulane",
    "foiltilt_tam_b4_guide",
    "nerdleagues_tam_b4_guide",
    "draftsim_tam_b3_guide",
    "scryfall_card_docs",
    "deckcheck_chulane_e4lxzizcon",
    "themanagrove_chulane_16",
    "moxgate_chulane_guide",
    "cedh_db_chulane_midrange",
    "draftsim_chulane_guide",
    "tcgplayer_chulane_guide",
    "chulane_combo_screen",
    "cardmarket_price_guide_announcement",
}


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _admission_errors(where: str, row: dict[str, Any], what: str) -> list[str]:
    """Shared cohort-admission gates: size, plan, completeness, dedupe,
    independent attestation, eligible source, recorded status."""
    errors = []
    denominator = row.get("N")
    if row.get("status") != "recorded":
        errors.append(f"{where}: {what} requires status=recorded")
    if row.get("source") not in DENOMINATOR_SOURCES:
        errors.append(f"{where}: {what} requires a denominator source, not {row.get('source')!r}")
    if row.get("bracket") is None:
        errors.append(f"{where}: {what} requires a bracket")
    if not _is_int(denominator) or denominator < 20:
        errors.append(f"{where}: {what} requires N>=20")
    if row.get("primary_plan_evidence") is not True:
        errors.append(f"{where}: {what} requires primary-plan evidence")
    if row.get("complete_lists") is not True:
        errors.append(f"{where}: {what} requires complete lists")
    if row.get("dedupe_evidence") is not True:
        errors.append(f"{where}: {what} requires deduplication evidence")
    if row.get("independent_attestation") is not True:
        errors.append(f"{where}: {what} requires independent attestation")
    return errors


def validate_rows(rows: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    if not rows:
        return ["register: empty register is not valid evidence"]
    seen_keys: set[tuple[Any, ...]] = set()
    cohort_keys: set[tuple[Any, ...]] = set()
    deck_keys: set[tuple[Any, ...]] = set()
    hash_groups: dict[tuple[Any, ...], list[tuple[int, dict[str, Any]]]] = defaultdict(list)

    for index, row in enumerate(rows, start=1):
        where = f"row {index}"
        if not isinstance(row, dict):
            errors.append(f"{where}: not an object")
            continue
        for field in ("row_type", "commander", "source", "bracket", "decktype", "status", "evidence_date"):
            if field not in row:
                errors.append(f"{where}: missing {field}")
        if row.get("row_type") not in ROW_TYPES:
            errors.append(f"{where}: invalid row_type {row.get('row_type')!r}")
        if row.get("source") not in SOURCES:
            errors.append(f"{where}: invalid source {row.get('source')!r}")
        if row.get("bracket") not in BRACKETS:
            errors.append(f"{where}: invalid bracket {row.get('bracket')!r}")
        if row.get("status") not in STATUSES:
            errors.append(f"{where}: invalid status {row.get('status')!r}")
        if row.get("pooled") is not False:
            errors.append(f"{where}: pooled must be explicitly false")
        if row.get("strength_claim") is not False:
            errors.append(f"{where}: strength_claim must be explicitly false")

        n = row.get("n")
        denominator = row.get("N")
        for name, value in (("n", n), ("N", denominator)):
            if value is not None and (not _is_int(value) or value < 0):
                errors.append(f"{where}: {name} must be a non-negative integer or null")
        if _is_int(n) and _is_int(denominator) and n > denominator:
            errors.append(f"{where}: n exceeds N")
        status = row.get("status")
        if status == "measured_zero":
            if n != 0:
                errors.append(f"{where}: measured_zero requires n=0")
            if not _is_int(denominator) or denominator <= 0:
                errors.append(f"{where}: measured_zero requires a real denominator N>0")
        if status in NO_COUNT_STATUSES and n is not None:
            errors.append(f"{where}: {status} must not carry a count n (unknown is not zero)")
        if status == "source_missing" and denominator is not None:
            errors.append(f"{where}: source_missing must not carry a denominator N")
        if status == "sample_too_small" and row.get("row_type") in {"cohort", "card_evidence_summary"}:
            if not _is_int(denominator) or denominator >= 20:
                errors.append(f"{where}: sample_too_small cohort/summary requires N<20")
        if status == "duplicate" and not (row.get("duplicate_group") or row.get("duplicate_of")):
            errors.append(f"{where}: duplicate requires duplicate_group or duplicate_of")

        if row.get("threshold_qualified") is True:
            if row.get("row_type") != "cohort":
                errors.append(f"{where}: only cohort rows can be threshold_qualified")
            errors.extend(_admission_errors(where, row, "threshold_qualified"))
            if not row.get("stable_id") or not row.get("source_url"):
                errors.append(f"{where}: threshold_qualified requires stable_id and source_url")

        oracle_id = row.get("oracle_id")
        if oracle_id is not None and not UUID_RE.match(str(oracle_id)):
            errors.append(f"{where}: oracle_id is not a UUID")
        if row.get("card_level_rows_admitted") is True:
            if row.get("row_type") != "card_evidence_summary":
                errors.append(f"{where}: only card_evidence_summary rows can admit card rows")
            if not oracle_id:
                errors.append(f"{where}: admitted card rows require oracle_id")
            if not _is_int(n) or n < 2:
                errors.append(f"{where}: admitted card rows require n>=2")
            errors.extend(_admission_errors(where, row, "admitted card rows"))
        if row.get("contribution_applied") is True:
            if not _is_int(n) or n < 2:
                errors.append(f"{where}: an applied contribution requires n>=2")
            errors.extend(_admission_errors(where, row, "applied contribution"))

        lift = row.get("lift")
        if lift is not None:
            a, b, ab = row.get("lift_A"), row.get("lift_B"), row.get("lift_AB")
            errors.extend(_admission_errors(where, row, "lift"))
            if not row.get("lift_cohort_id"):
                errors.append(f"{where}: lift requires lift_cohort_id binding it to one cohort")
            if not all(_is_int(v) for v in (a, b, ab, denominator)):
                errors.append(f"{where}: lift requires integer N/A/B/AB from one cohort")
            elif denominator < 20 or ab < 2 or a == 0 or b == 0:
                errors.append(f"{where}: lift requires N>=20, A>0, B>0, AB>=2")
            elif ab > min(a, b) or max(a, b, ab) > denominator:
                errors.append(f"{where}: lift requires AB<=min(A,B) and A,B,AB<=N")
            else:
                expected = (ab * denominator) / (a * b)
                if abs(float(lift) - expected) > 1e-9:
                    errors.append(f"{where}: lift does not equal AB*N/(A*B)")

        if row.get("row_type") == "price":
            amounts = {name: row.get(name) for name in ("display_price", "display_amount", "native_amount_eur")}
            if amounts["native_amount_eur"] is not None:
                errors.append(f"{where}: native price values must never be committed to the register")
            if row.get("commander") == "Chulane, Teller of Tales":
                if any(value is not None for value in amounts.values()):
                    errors.append(f"{where}: Chulane prices are not displayed or stored")
                if row.get("budget_highlight") is True:
                    errors.append(f"{where}: Chulane prices must not be budget-highlighted")
            if status == "unknown" and any(value is not None for value in amounts.values()):
                errors.append(f"{where}: unknown price must not carry an amount")
            if any(value == 0 for value in amounts.values()):
                errors.append(f"{where}: unknown price must not display as zero/free")
            if row.get("budget_highlight") is True:
                if row.get("dedupe_basis") != "oracle_id":
                    errors.append(f"{where}: budget highlight requires oracle_id dedupe")
                if status != "recorded" or not amounts["display_amount"]:
                    errors.append(f"{where}: budget highlight requires a recorded positive amount")

        key = (
            row.get("row_type"), row.get("commander"), row.get("source"), row.get("bracket"),
            row.get("decktype"), row.get("stable_id"), row.get("oracle_id"), row.get("metric"),
        )
        if key in seen_keys:
            errors.append(f"{where}: duplicate register key {key!r}")
        seen_keys.add(key)
        if row.get("row_type") == "cohort":
            cohort_key = (row.get("commander"), row.get("source"), row.get("bracket"), row.get("decktype"))
            if cohort_key in cohort_keys:
                errors.append(f"{where}: duplicate cohort {cohort_key!r}")
            cohort_keys.add(cohort_key)
        if row.get("row_type") == "deck" and row.get("stable_id"):
            deck_key = (row.get("commander"), row.get("source"), row.get("bracket"), row.get("stable_id"))
            if deck_key in deck_keys:
                errors.append(f"{where}: same deck stable_id recorded twice {deck_key!r}")
            deck_keys.add(deck_key)
        if row.get("content_hash_prefix"):
            hash_groups[(row.get("commander"), row.get("bracket"), row["content_hash_prefix"])].append((index, row))

    for group_key, members in hash_groups.items():
        if len(members) < 2:
            continue
        duplicates = [i for i, r in members if r.get("status") == "duplicate"]
        canonical = [i for i, r in members if r.get("status") != "duplicate"]
        if len(canonical) != 1 or len(duplicates) != len(members) - 1:
            errors.append(
                f"hash group {group_key!r}: cross-source copies must be marked duplicate "
                f"(rows {[i for i, _ in members]})"
            )
    return errors


def validate_manifest(manifest: dict[str, Any], base: Path) -> list[str]:
    errors: list[str] = []
    if manifest.get("refs") != [2248, 2254]:
        errors.append("manifest: refs must be [2248, 2254]")
    if manifest.get("activation") is not False:
        errors.append("manifest: activation must be false")
    if manifest.get("merge") is not False:
        errors.append("manifest: merge must be false")
    if manifest.get("branch") != "research/evidence-gaps-2248-2254-20261214":
        errors.append("manifest: unexpected branch")

    files = manifest.get("files", [])
    paths = [entry.get("path") for entry in files]
    if set(paths) != EXPECTED_FILES or len(paths) != len(EXPECTED_FILES):
        errors.append(f"manifest: files must be exactly {sorted(EXPECTED_FILES)}")
    for entry in files:
        path = entry.get("path")
        digest = entry.get("sha256")
        if not path or not digest or not SHA_RE.match(str(digest)):
            errors.append(f"manifest: invalid entry {entry!r}")
            continue
        candidates = [base / path, base.parents[2] / path]
        local = next((candidate for candidate in candidates if candidate.is_file()), None)
        if local is None:
            errors.append(f"manifest: missing local file {path}")
            continue
        if hashlib.sha256(local.read_bytes()).hexdigest() != digest:
            errors.append(f"manifest: sha256 mismatch {path}")
        if entry.get("bytes") != local.stat().st_size:
            errors.append(f"manifest: bytes mismatch {path}")

    sources = manifest.get("sources", [])
    source_ids = [entry.get("id") for entry in sources]
    if len(source_ids) != len(set(source_ids)):
        errors.append("manifest: duplicate source ids")
    missing = EXPECTED_SOURCE_IDS - set(source_ids)
    if missing:
        errors.append(f"manifest: missing sources {sorted(missing)}")
    for entry in sources:
        if not entry.get("url") or not entry.get("retrieved_on"):
            errors.append(f"manifest: source {entry.get('id')!r} requires url and retrieved_on")
        digest = entry.get("sha256")
        if digest is None:
            if not entry.get("content_hash_status"):
                errors.append(f"manifest: source {entry.get('id')!r} without sha256 requires content_hash_status")
        elif not SHA_RE.match(str(digest)):
            errors.append(f"manifest: source {entry.get('id')!r} has invalid sha256")
        if "bytes" in entry and (not _is_int(entry["bytes"]) or entry["bytes"] <= 0):
            errors.append(f"manifest: source {entry.get('id')!r} has invalid bytes")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("register", type=Path)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args(argv)
    rows = [json.loads(line) for line in args.register.read_text(encoding="utf-8").splitlines() if line.strip()]
    errors = validate_rows(rows)
    if args.manifest:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        errors.extend(validate_manifest(manifest, args.manifest.parent))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"OK {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
