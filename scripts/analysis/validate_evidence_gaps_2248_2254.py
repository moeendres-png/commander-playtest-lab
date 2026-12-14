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
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_rows(rows: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    seen_keys: set[tuple[Any, ...]] = set()
    cohort_keys: set[tuple[Any, ...]] = set()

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
        if row.get("pooled") is True:
            errors.append(f"{where}: pooled cohorts are forbidden")
        if row.get("strength_claim") is True:
            errors.append(f"{where}: usage/guide/lift must not claim card strength")

        n = row.get("n")
        denominator = row.get("N")
        for name, value in (("n", n), ("N", denominator)):
            if value is not None and (not _is_int(value) or value < 0):
                errors.append(f"{where}: {name} must be a non-negative integer or null")
        if _is_int(n) and _is_int(denominator) and n > denominator:
            errors.append(f"{where}: n exceeds N")
        if row.get("status") == "measured_zero" and n != 0:
            errors.append(f"{where}: measured_zero requires n=0")
        if row.get("status") in {"source_missing", "not_loaded", "not_displayed"} and n == 0:
            errors.append(f"{where}: missing/not-loaded/not-displayed must not use n=0")
        if row.get("status") == "sample_too_small" and _is_int(denominator) and denominator >= 20:
            errors.append(f"{where}: sample_too_small contradicts N>=20")
        if row.get("threshold_qualified") is True:
            if not _is_int(denominator) or denominator < 20:
                errors.append(f"{where}: threshold_qualified requires N>=20")
            if row.get("primary_plan_evidence") is not True:
                errors.append(f"{where}: threshold_qualified requires primary-plan evidence")
            if row.get("complete_lists") is not True:
                errors.append(f"{where}: threshold_qualified requires complete lists")

        oracle_id = row.get("oracle_id")
        if oracle_id is not None and not UUID_RE.match(str(oracle_id)):
            errors.append(f"{where}: oracle_id is not a UUID")
        if row.get("row_type") == "card_evidence_summary" and row.get("card_level_rows_admitted") is True:
            if not oracle_id:
                errors.append(f"{where}: admitted card rows require oracle_id")

        lift = row.get("lift")
        if lift is not None:
            a, b, ab = row.get("lift_A"), row.get("lift_B"), row.get("lift_AB")
            if not all(_is_int(v) for v in (a, b, ab, denominator)):
                errors.append(f"{where}: lift requires integer N/A/B/AB from one cohort")
            elif denominator < 20 or ab < 2 or a == 0 or b == 0:
                errors.append(f"{where}: lift requires N>=20, A>0, B>0, AB>=2")
            else:
                expected = (ab * denominator) / (a * b)
                if abs(float(lift) - expected) > 1e-9:
                    errors.append(f"{where}: lift does not equal AB*N/(A*B)")

        if row.get("row_type") == "price":
            if row.get("commander") == "Chulane, Teller of Tales" and row.get("display_price") is not None:
                errors.append(f"{where}: Chulane prices are not displayed")
            if row.get("native_amount_eur") is not None and row.get("commit_price_values") is True:
                errors.append(f"{where}: native price values must not be committed")
            if row.get("display_amount") == 0:
                errors.append(f"{where}: unknown price must not display as zero/free")
            if row.get("budget_highlight") is True and row.get("dedupe_basis") != "oracle_id":
                errors.append(f"{where}: budget highlight requires oracle_id dedupe")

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
    return errors


def validate_manifest(manifest: dict[str, Any], base: Path) -> list[str]:
    errors: list[str] = []
    for entry in manifest.get("files", []):
        path = entry.get("path")
        digest = entry.get("sha256")
        if not path or not digest or not SHA_RE.match(str(digest)):
            errors.append(f"manifest: invalid entry {entry!r}")
            continue
        candidates = [base / path, base.parents[2] / path]
        local = next((candidate for candidate in candidates if candidate.is_file()), None)
        if entry.get("role") == "package_file" or entry.get("local_file") is True:
            if local is None:
                errors.append(f"manifest: missing local file {path}")
            elif hashlib.sha256(local.read_bytes()).hexdigest() != digest:
                errors.append(f"manifest: sha256 mismatch {path}")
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
