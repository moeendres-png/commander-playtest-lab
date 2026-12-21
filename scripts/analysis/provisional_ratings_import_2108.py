#!/usr/bin/env python3
"""Import private working judgments into the owner-local provisional store (Refs #2108).

Reads one private JSONL (never committed), validates every row with the Studio's provisional
validator, drops land (by default) and hold rows into report counts, and writes the verified rows plus a
manifest under ``<data-folder>/provisional_ratings/``. The data folder and the input must lie
outside the repository (fail closed). Only counts are printed, never card data. Any invalid row
makes the run exit non-zero without writing anything.

Land rows are dropped into the counts unless ``--include-lands`` is given (Refs #2462: lands get
a provisional star tier in the lane); a HOLD row never enters, land or not.

Input row keys: ``alias_id, h_base, status, player_scaling, role, reason, limit, commander,
oracle_id, name, basis`` plus the optional land markers ``land`` and ``type_line``.

``--scaling-input`` is the separate scaling-supplement mode: rows ``{commander, oracle_id, name,
player_scaling, basis}`` only (no H, status, tier or land key) are written to
``<deck>_scaling.jsonl`` and the per-deck ``scaling`` pin of the manifest. It never touches the
rows file. A hold, extra-key or otherwise invalid row exits non-zero and writes nothing.

``--corrections-input`` is the separate corrections mode: rows ``{commander, oracle_id, name,
h_old, h_new, reason, source, decided_at}`` only are written to ``<deck>_corrections.jsonl`` and
the per-deck ``corrections`` pin. Every row must point at a card whose stored provisional H is
``h_old`` (a stale or unknown row exits non-zero and nothing is written). Rows are added to the
verified existing corrections of the deck, a repeated card replaces its earlier correction, and
a corrupt existing corrections file blocks the import. The rows file is never touched.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from commander_lab.studio import provisional_ratings, rating_release_gate

_INPUT_KEYS = frozenset(
    {
        "alias_id",
        "h_base",
        "status",
        "player_scaling",
        "role",
        "reason",
        "limit",
        "commander",
        "oracle_id",
        "name",
        "basis",
        "land",
        "type_line",
    }
)
_ROW_KEYS = (
    "oracle_id",
    "name",
    "h_base",
    "status",
    "player_scaling",
    "role",
    "reason",
    "limit",
    "basis",
)


def _is_land(row: Mapping[str, object]) -> bool:
    if row.get("land") is True:
        return True
    type_line = row.get("type_line")
    if isinstance(type_line, str):
        return "land" in type_line.split("//", 1)[0].casefold()
    return False


def _convert(raw: object, line_no: int) -> tuple[str, dict[str, object], bool]:
    """Return ``(deck, provisional row, is_land)`` or raise on any defect."""
    if not isinstance(raw, Mapping):
        raise provisional_ratings.ProvisionalRatingsError(f"line {line_no} is not an object")
    forbidden = rating_release_gate._contains_forbidden_mixed_key(raw)
    if forbidden is not None:
        raise provisional_ratings.ProvisionalRatingsError(f"forbidden field on line {line_no}")
    unknown = sorted(str(k) for k in raw if k not in _INPUT_KEYS)
    if unknown:
        raise provisional_ratings.ProvisionalRatingsError(f"unexpected keys on line {line_no}")
    deck = raw.get("commander")
    if not isinstance(deck, str) or deck not in rating_release_gate.SUPPORTED_DECKS:
        raise provisional_ratings.ProvisionalRatingsError(f"bad commander on line {line_no}")
    status = raw.get("status")
    if not isinstance(status, str):
        raise provisional_ratings.ProvisionalRatingsError(f"bad status on line {line_no}")
    candidate: dict[str, object] = {key: raw[key] for key in _ROW_KEYS if key in raw}
    candidate["status"] = status.strip().casefold()
    if _is_land(raw):
        candidate["land"] = True
    row = provisional_ratings.validate_row(candidate, line_no)
    return deck, row, bool(row["land"])


def _read_input(
    path: Path, include_lands: bool = False
) -> tuple[dict[str, list[dict[str, object]]], Counter[str]]:
    decks: dict[str, list[dict[str, object]]] = {}
    seen: dict[str, set[str]] = {}
    report: Counter[str] = Counter()
    invalid_lines: list[int] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        report["rows"] += 1
        try:
            deck, row, is_land = _convert(rating_release_gate._loads_strict(line), line_no)
            oid = str(row["oracle_id"])
            if oid in seen.setdefault(deck, set()):
                raise provisional_ratings.ProvisionalRatingsError(f"duplicate on line {line_no}")
        except (ValueError, TypeError):
            report["invalid_rows"] += 1
            invalid_lines.append(line_no)
            continue
        seen[deck].add(oid)
        if is_land and not include_lands:
            report["dropped_land"] += 1
        elif row["status"] == provisional_ratings.STATUS_HOLD:
            report["dropped_hold"] += 1
        else:
            if is_land:
                report["included_land"] += 1
            decks.setdefault(deck, []).append(row)
    if invalid_lines:
        print("invalid_line_numbers=" + ",".join(str(n) for n in invalid_lines[:20]))
    return decks, report


_SCALING_INPUT_KEYS = frozenset({"commander", "oracle_id", "name", "player_scaling", "basis"})


def _convert_scaling(raw: object, line_no: int) -> tuple[str, dict[str, object]]:
    if not isinstance(raw, Mapping):
        raise provisional_ratings.ProvisionalRatingsError(f"line {line_no} is not an object")
    unknown = sorted(str(k) for k in raw if k not in _SCALING_INPUT_KEYS)
    if unknown:
        raise provisional_ratings.ProvisionalRatingsError(f"unexpected keys on line {line_no}")
    deck = raw.get("commander")
    if not isinstance(deck, str) or deck not in rating_release_gate.SUPPORTED_DECKS:
        raise provisional_ratings.ProvisionalRatingsError(f"bad commander on line {line_no}")
    candidate = {key: value for key, value in raw.items() if key != "commander"}
    candidate.setdefault("basis", "")
    return deck, provisional_ratings.validate_scaling_row(candidate, line_no)


def _read_scaling_input(path: Path) -> tuple[dict[str, list[dict[str, object]]], Counter[str]]:
    decks: dict[str, list[dict[str, object]]] = {}
    seen: dict[str, set[str]] = {}
    report: Counter[str] = Counter()
    invalid_lines: list[int] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        report["scaling_rows"] += 1
        try:
            deck, row = _convert_scaling(rating_release_gate._loads_strict(line), line_no)
            oid = str(row["oracle_id"])
            if oid in seen.setdefault(deck, set()):
                raise provisional_ratings.ProvisionalRatingsError(f"duplicate on line {line_no}")
        except (ValueError, TypeError):
            report["invalid_rows"] += 1
            invalid_lines.append(line_no)
            continue
        seen[deck].add(oid)
        decks.setdefault(deck, []).append(row)
    if invalid_lines:
        print("invalid_line_numbers=" + ",".join(str(n) for n in invalid_lines[:20]))
    return decks, report


def _run_scaling(args: argparse.Namespace, repo_root: Path) -> int:
    if args.scaling_input.resolve().is_relative_to(repo_root):
        print("refusing private input inside repository")
        return 2
    try:
        decks, report = _read_scaling_input(args.scaling_input)
    except (OSError, UnicodeDecodeError):
        print("cannot read input file")
        return 2
    summary = f"scaling_rows={report['scaling_rows']} invalid_rows={report['invalid_rows']}"
    if report["invalid_rows"]:
        print(summary + " written=0")
        return 2
    if not decks:
        print(summary + " written=0 nothing importable")
        return 2
    try:
        written = provisional_ratings.write_provisional_scaling(
            args.data_folder, decks, repo_root=repo_root
        )
    except (OSError, ValueError) as exc:
        print(summary + f" written=0 {type(exc).__name__}")
        return 2
    counts = " ".join(f"{deck}={count}" for deck, count in sorted(written.items()))
    print(summary + " written: " + counts)
    return 0


def _read_corrections_input(
    path: Path, data_folder: Path, repo_root: Path
) -> tuple[dict[str, dict[str, dict[str, object]]], Counter[str]]:
    decks: dict[str, dict[str, dict[str, object]]] = {}
    stored: dict[str, dict[str, dict[str, object]] | None] = {}
    report: Counter[str] = Counter()
    invalid_lines: list[int] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        report["correction_rows"] += 1
        try:
            row = provisional_ratings.validate_correction_row(
                rating_release_gate._loads_strict(line), line_no
            )
            deck, oid = str(row["commander"]), str(row["oracle_id"])
            if oid in decks.setdefault(deck, {}):
                raise provisional_ratings.ProvisionalRatingsError(f"duplicate on line {line_no}")
        except (ValueError, TypeError):
            report["invalid_rows"] += 1
            invalid_lines.append(line_no)
            continue
        if deck not in stored:
            stored[deck] = provisional_ratings.load_provisional_ratings(
                data_folder, deck, repo_root=repo_root
            )
        current = stored[deck]
        card = current.get(oid) if current else None
        if (
            card is None
            or card["status"] != provisional_ratings.STATUS_OK
            or card["h_base"] != row["h_old"]
        ):
            report["stale_rows"] += 1
        decks[deck][oid] = row
    if invalid_lines:
        print("invalid_line_numbers=" + ",".join(str(n) for n in invalid_lines[:20]))
    return decks, report


def _merge_with_existing(
    data_folder: Path, repo_root: Path, decks: Mapping[str, Mapping[str, dict[str, object]]]
) -> dict[str, list[dict[str, object]]] | None:
    """New rows over the verified existing corrections; ``None`` if an existing file is corrupt."""
    merged: dict[str, list[dict[str, object]]] = {}
    for deck, new_rows in decks.items():
        existing_path = (
            data_folder
            / provisional_ratings.FOLDER_NAME
            / f"{deck}{provisional_ratings.CORRECTIONS_SUFFIX}.jsonl"
        )
        combined: dict[str, dict[str, object]] = {}
        if existing_path.exists() or existing_path.is_symlink():
            existing = provisional_ratings.load_provisional_corrections(
                data_folder, deck, repo_root=repo_root
            )
            if existing is None:
                return None
            combined.update(existing)
        combined.update(new_rows)
        merged[deck] = list(combined.values())
    return merged


def _run_corrections(args: argparse.Namespace, repo_root: Path) -> int:
    if args.corrections_input.resolve().is_relative_to(repo_root):
        print("refusing private input inside repository")
        return 2
    try:
        decks, report = _read_corrections_input(args.corrections_input, args.data_folder, repo_root)
    except (OSError, UnicodeDecodeError):
        print("cannot read input file")
        return 2
    summary = (
        f"correction_rows={report['correction_rows']} invalid_rows={report['invalid_rows']} "
        f"stale_rows={report['stale_rows']}"
    )
    if report["invalid_rows"] or report["stale_rows"]:
        print(summary + " written=0")
        return 2
    if not decks or not any(decks.values()):
        print(summary + " written=0 nothing importable")
        return 2
    merged = _merge_with_existing(args.data_folder, repo_root, decks)
    if merged is None:
        print(summary + " written=0 existing corrections file is not verifiable")
        return 2
    try:
        written = provisional_ratings.write_provisional_corrections(
            args.data_folder, merged, repo_root=repo_root
        )
    except (OSError, ValueError) as exc:
        print(summary + f" written=0 {type(exc).__name__}")
        return 2
    counts = " ".join(f"{deck}={count}" for deck, count in sorted(written.items()))
    print(summary + " written: " + counts)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path)
    source.add_argument("--scaling-input", type=Path)
    source.add_argument("--corrections-input", type=Path)
    parser.add_argument("--data-folder", required=True, type=Path)
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument(
        "--include-lands",
        action="store_true",
        help="rows mode only: write land rows (default off: lands are dropped into the counts)",
    )
    args = parser.parse_args(argv)
    repo_root = (args.repo_root or rating_release_gate._default_repo_root()).resolve()

    if args.data_folder.resolve().is_relative_to(repo_root):
        print("refusing provisional ratings inside repository: data folder rejected")
        return 2
    if args.scaling_input is not None:
        return _run_scaling(args, repo_root)
    if args.corrections_input is not None:
        return _run_corrections(args, repo_root)
    if args.input.resolve().is_relative_to(repo_root):
        print("refusing private input inside repository")
        return 2
    try:
        decks, report = _read_input(args.input, args.include_lands)
    except (OSError, UnicodeDecodeError):
        print("cannot read input file")
        return 2

    summary = (
        f"rows={report['rows']} invalid_rows={report['invalid_rows']} "
        f"dropped_land={report['dropped_land']} dropped_hold={report['dropped_hold']}"
    )
    if args.include_lands:
        summary += f" included_land={report['included_land']}"
    if report["invalid_rows"]:
        print(summary + " written=0")
        return 2
    if not decks:
        print(summary + " written=0 nothing importable")
        return 2
    try:
        written = provisional_ratings.write_provisional_ratings(
            args.data_folder, decks, repo_root=repo_root, allow_lands=args.include_lands
        )
    except (OSError, ValueError) as exc:
        print(summary + f" written=0 {type(exc).__name__}")
        return 2
    counts = " ".join(f"{deck}={count}" for deck, count in sorted(written.items()))
    print(summary + " written: " + counts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
