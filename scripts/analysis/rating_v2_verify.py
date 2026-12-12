"""Verify the published V2 diagnostic without admitting it to Studio ratings."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path
from statistics import mean, median
from typing import TypedDict
from uuid import UUID

ARCHIVE_MANIFEST_SHA256 = "fd0b7585285e0f7dab8ffe2694c40ebaab83a81ef9c13f18e3b9c355cc024f39"
ARCHIVE_DIRECTORY = "data/card_understanding/v2_provisional_2026-12-12"
_MODELS = {"tam": "TAM-FUNCTION-B3-4P-V2", "chulane": "CHULANE-LANDVALUE-B3-6TO8P-V2"}
_PARTS = {
    "tam": ("tam-provisional-v2.jsonl",),
    "chulane": tuple(f"chulane-provisional-v2.part{i:02}.jsonl" for i in range(4)),
}
_FILES = {
    "README.md",
    "summary.json",
    "pilot-metrics.json",
    *(p for parts in _PARTS.values() for p in parts),
}
_FIELDS = frozenset(
    [
        "H",
        "band",
        "components",
        "confidence",
        "deck",
        "holistic",
        "model_id",
        "name",
        "notes",
        "oracle_digest",
        "oracle_id",
        "primary_role",
        "provisional_status",
        "reason",
        "risk",
        "rule_claims",
        "secondary_role",
        "status",
        "table_sensitivity",
        "uncertainty",
        "wave",
    ]
)
_WEIGHTS = {"tam": (500, 250, 250, 250), "chulane": (450, 250, 375, 300)}
_CRITERIA = ("K1", "K2", "K3", "K4")
_BANDS = ((90, "S"), (75, "A"), (60, "B"), (45, "C"), (25, "D"), (0, "F"))
_DIGEST = re.compile(r"[0-9a-f]{64}")
_MAX_FILE = 3 * 1024 * 1024
_MAX_ROW = 16 * 1024


class VerificationError(ValueError):
    """Stable audit classification without echoing rating data."""

    def __init__(self, code: str, where: str) -> None:
        super().__init__(f"{code}: {where}")
        self.code = code


class ContextCounts(TypedDict):
    rows: int
    rated: int
    hold: int
    bands: dict[str, int]
    mean_H: float
    median_H: float
    min_H: int
    max_H: int
    confidence: dict[str, int]


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("duplicate key")
    return result


def _finite(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("nonfinite number")
    return value


def _object(raw: bytes, where: str) -> dict[str, object]:
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_constant=_finite,
            parse_float=_finite,
        )
    except (ValueError, RecursionError):
        raise VerificationError("schema", where) from None
    if not isinstance(value, dict):
        raise VerificationError("schema", where)
    return value


def _read(directory: Path, name: str) -> bytes:
    try:
        with (directory / name).open("rb") as file:
            raw = file.read(_MAX_FILE + 1)
    except OSError:
        raise VerificationError("file_digest", name) from None
    if len(raw) > _MAX_FILE:
        raise VerificationError("file_digest", name)
    return raw


def _hash(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _grid(value: object, lower: int = 0, upper: int = 100) -> bool:
    return type(value) is int and lower <= value <= upper and value % 5 == 0


def formula_score(deck: str, components: object) -> int:
    """Reproduce #2317's provisional formula with exact half-up arithmetic."""
    if (
        deck not in _WEIGHTS
        or not isinstance(components, dict)
        or set(components) != set(_CRITERIA)
    ):
        raise VerificationError("score_input", "criteria")
    values = tuple(components[key] for key in _CRITERIA)
    if not all(
        _grid(value, -40, 40) if key == "K3" else _grid(value)
        for key, value in zip(_CRITERIA, values, strict=True)
    ):
        raise VerificationError("score_input", "criteria")
    scaled = sum(value * weight for value, weight in zip(values, _WEIGHTS[deck], strict=True))
    return 5 * ((min(100_000, max(0, scaled)) + 2_500) // 5_000)


def _oracle_id(value: object) -> bool:
    if isinstance(value, str):
        try:
            return str(UUID(value)) == value
        except ValueError:
            pass
    return False


def _audit_rows(deck: str, files: dict[str, bytes]) -> tuple[ContextCounts, dict[str, str], int]:
    identities: dict[str, str] = {}
    bands: Counter[str] = Counter()
    confidence: Counter[str] = Counter()
    scores: list[int] = []
    claims = 0
    for name in _PARTS[deck]:
        raw = files[name]
        if not raw.endswith(b"\n"):
            raise VerificationError("schema", name)
        for line_num, line in enumerate(raw.splitlines(), start=1):
            where = f"{name}:{line_num}"
            if len(line) > _MAX_ROW:
                raise VerificationError("schema", where)
            row = _object(line, where)
            if (
                set(row) != _FIELDS
                or row["deck"] != deck
                or row["model_id"] != _MODELS[deck]
                or row["provisional_status"] != "PROVISIONAL_SINGLE_FAMILY_NOT_CALIBRATED"
                or not isinstance(row["rule_claims"], list)
                or not all(isinstance(item, dict) for item in row["rule_claims"])
                or row["confidence"] not in ("high", "medium", "low")
                or not isinstance(row["name"], str)
                or not row["name"].strip()
            ):
                raise VerificationError("schema", where)
            identity, digest = row["oracle_id"], row["oracle_digest"]
            if (
                not isinstance(identity, str)
                or not _oracle_id(identity)
                or identity in identities
                or not isinstance(digest, str)
                or not _DIGEST.fullmatch(digest)
            ):
                raise VerificationError("identity", where)
            identities[identity] = digest
            confidence[str(row["confidence"])] += 1
            claims += len(row["rule_claims"])
            if row["status"] == "HOLD_RULES":
                if any(row[key] is not None for key in ("H", "band", "holistic")) or row[
                    "components"
                ] not in (None, dict.fromkeys(_CRITERIA)):
                    raise VerificationError("schema", where)
                continue
            if row["status"] != "RATED":
                raise VerificationError("schema", where)
            try:
                score = formula_score(deck, row["components"])
            except VerificationError:
                raise VerificationError("score_arithmetic", where) from None
            band = next(label for floor, label in _BANDS if score >= floor)
            if (
                not _grid(row["H"])
                or row["H"] != score
                or row["band"] != band
                or not _grid(row["holistic"])
            ):
                raise VerificationError("score_arithmetic", where)
            scores.append(score)
            bands[band] += 1
    if not scores:
        raise VerificationError("coverage", deck)
    return (
        {
            "rows": len(identities),
            "rated": len(scores),
            "hold": len(identities) - len(scores),
            "bands": dict(bands),
            "mean_H": round(mean(scores), 2),
            "median_H": median(scores),
            "min_H": min(scores),
            "max_H": max(scores),
            "confidence": dict(confidence),
        },
        identities,
        claims,
    )


def verify(
    directory: Path, expected_manifest_sha256: str = ARCHIVE_MANIFEST_SHA256
) -> dict[str, object]:
    """Read and hash each payload once. The result is archival, never a release receipt."""
    sealed = _read(directory, "manifest.json")
    digest = _hash(sealed)
    if digest != expected_manifest_sha256:
        raise VerificationError("manifest_digest", "manifest.json")
    manifest = _object(sealed, "manifest.json")
    files = manifest.get("files")
    if (
        manifest.get("dataset") != "card-ratings-v2-provisional-2026-12-12"
        or manifest.get("models") != _MODELS
        or manifest.get("gates") != "NOT_PASSED"
        or manifest.get("production_import") != "BLOCKED_NOT_PERFORMED"
        or manifest.get("calibration") != "NOT_ESTABLISHED"
        or manifest.get("table_measurement") != "UNMEASURED"
        or not isinstance(files, dict)
        or set(files) != _FILES
    ):
        raise VerificationError("schema", "manifest.json")
    captured = {}
    for name in sorted(_FILES):
        raw = _read(directory, name)
        if files[name] != {"sha256": _hash(raw), "bytes": len(raw)}:
            raise VerificationError("file_digest", name)
        captured[name] = raw
    combined = manifest.get("chulane_combined")
    if not isinstance(combined, dict) or combined.get("sha256") != _hash(
        b"".join(captured[name] for name in _PARTS["chulane"])
    ):
        raise VerificationError("file_digest", "Chulane combined parts")
    checksums = _read(directory, "SHA256SUMS")
    expected_lines = {f"{_hash(raw)}  {name}".encode() for name, raw in captured.items()}
    expected_lines.add(f"{digest}  manifest.json".encode())
    checksum_lines = checksums.splitlines()
    if len(checksum_lines) != len(expected_lines) or set(checksum_lines) != expected_lines:
        raise VerificationError("file_digest", "SHA256SUMS")

    tam, tam_ids, tam_claims = _audit_rows("tam", captured)
    chulane, chulane_ids, chulane_claims = _audit_rows("chulane", captured)
    recap = {"tam": tam, "chulane": chulane}
    if recap != _object(captured["summary.json"], "summary.json"):
        raise VerificationError("coverage", "summary.json")
    counts = {
        deck: {"rows": summary["rows"], "rated": summary["rated"], "hold": summary["hold"]}
        for deck, summary in recap.items()
    }
    total = {
        field: sum(summary[field] for summary in counts.values())
        for field in ("rows", "rated", "hold")
    }
    if (
        manifest.get("counts") != {**counts, "total": total}
        or combined.get("rows") != chulane["rows"]
    ):
        raise VerificationError("coverage", "manifest.json")
    common = tam_ids.keys() & chulane_ids.keys()
    if any(tam_ids[identity] != chulane_ids[identity] for identity in common):
        raise VerificationError("identity", "cross-context factual digest")
    return {
        "classification": "ARCHIVAL_STRUCTURE_AND_ARITHMETIC",
        "manifest_sha256": digest,
        "production_release": "BLOCKED",
        "by_context": recap,
        "coverage": {
            "total_rows": total["rows"],
            "rated": total["rated"],
            "hold": total["hold"],
            "distinct_oracle_ids": len(tam_ids.keys() | chulane_ids.keys()),
            "cross_context_oracle_ids": len(common),
        },
        "mechanics": {
            "claims_declared": tam_claims + chulane_claims,
            "verdict": "UNVERIFIED",
            "oracle_facts_bytes_verified": False,
        },
        "pilot": {
            "raw_sessions_verified": False,
            "gates": "NOT_PASSED",
            "published_diagnostics": _object(captured["pilot-metrics.json"], "pilot-metrics.json"),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help=ARCHIVE_DIRECTORY)
    parser.add_argument("--manifest-sha256", default=ARCHIVE_MANIFEST_SHA256)
    args = parser.parse_args(argv)
    try:
        answer = verify(args.directory, args.manifest_sha256)
    except VerificationError as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(answer, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
