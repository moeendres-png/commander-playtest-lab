"""Verify pinned unified freeze and evidence bytes before any pilot draw."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from draw_guard import DRAW_BLOCKERS, verify_evidence
from freeze_successor import COMPONENTS, SCHEMA, verify_successor
from freeze_unified import sha256_bytes
from validator.v2core import parse_json_strict

_LIMIT = 16 * 1024 * 1024
_DIGEST = re.compile(r"[a-f0-9]{64}")
_RECORD = "V2_EXTERNAL_FREEZE_RECORD_V1"


class BindingError(ValueError):
    """An exact, non-sensitive failure to establish the prerequisites for a draw."""


def _read(path: Path, label: str) -> bytes:
    try:
        if not path.is_file():
            raise OSError
        with path.open("rb") as handle:
            raw = handle.read(_LIMIT + 1)
    except OSError:
        raise BindingError(f"READ_FAILED:{label}") from None
    if not raw or len(raw) > _LIMIT:
        raise BindingError(f"BYTES_OUT_OF_RANGE:{label}")
    return raw


def _parse(raw: bytes, label: str) -> dict:
    try:
        result = parse_json_strict(raw.decode("utf-8"), label)
    except (ValueError, RecursionError):
        raise BindingError(f"INVALID_JSON:{label}") from None
    if not isinstance(result, dict):
        raise BindingError(f"INVALID_JSON_OBJECT:{label}")
    return result


def _match(raw: bytes, expected: object, label: str) -> None:
    if not isinstance(expected, str) or not _DIGEST.fullmatch(expected) or expected == "0" * 64:
        raise BindingError(f"TRUSTED_HASH_REQUIRED:{label}")
    if sha256_bytes(raw) != expected:
        raise BindingError(f"HASH_MISMATCH:{label}")


def _capture(root: Path, copy: Path, name: object, label: str) -> bytes:
    if not isinstance(name, str) or "\\" in name or ":" in name:
        raise BindingError(f"BAD_PATH:{label}")
    rel = PurePosixPath(name)
    if rel.is_absolute() or ".." in rel.parts or not rel.parts or name != rel.as_posix():
        raise BindingError(f"BAD_PATH:{label}")
    source = root
    for part in rel.parts:
        source /= part
        if source.is_symlink():
            raise BindingError(f"BAD_PATH:{label}")
    raw = _read(source, label)
    target = copy / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.read_bytes() != raw:
        raise BindingError(f"CHANGED_DURING_CAPTURE:{label}")
    target.write_bytes(raw)
    return raw


def verify_draw_authority(
    freeze_path: Path,
    evidence_path: Path,
    *,
    expected_freeze_sha256: str,
    expected_evidence_sha256: str,
    now: datetime | None = None,
) -> list[str]:
    """Check two independently recorded pins, then process only captured bytes.

    This verifies the content delivered for evidence assessment. Actual issuers and
    the external record must already have been authenticated by the coordinator.
    """
    try:
        freeze_raw = _read(freeze_path, "freeze")
        _match(freeze_raw, expected_freeze_sha256, "freeze")
        frozen = _parse(freeze_raw, "freeze")
        components = frozen.get("components")
        if (
            frozen.get("schema") != SCHEMA
            or not isinstance(components, dict)
            or set(components) != set(COMPONENTS)
        ):
            raise BindingError("UNIFIED_FREEZE_REQUIRED")
        evidence_raw = _read(evidence_path, "evidence")
        _match(evidence_raw, expected_evidence_sha256, "evidence")
        entries = _parse(evidence_raw, "evidence").get("evidence")
        if not isinstance(entries, dict) or set(entries) != set(DRAW_BLOCKERS):
            raise BindingError("SIX_EVIDENCE_RECEIPTS_REQUIRED")
        with TemporaryDirectory(prefix="rating-draw-check-") as temp:
            freeze_copy, evidence_copy = Path(temp) / "freeze", Path(temp) / "evidence"
            freeze_copy.mkdir()
            evidence_copy.mkdir()
            frozen_path = freeze_copy / "freeze-manifest.unified.json"
            frozen_path.write_bytes(freeze_raw)
            receipts_path = evidence_copy / "evidence-manifest.json"
            receipts_path.write_bytes(evidence_raw)
            for role, (relative, _) in COMPONENTS.items():
                entry = components[role]
                if not isinstance(entry, dict) or entry.get("path") != relative:
                    raise BindingError(f"BAD_COMPONENT_ENTRY:{role}")
                _capture(freeze_path.parent, freeze_copy, relative, role)
            invalid = verify_successor(freeze_copy, frozen)
            if invalid:
                return invalid
            for blocker in DRAW_BLOCKERS:
                entry = entries[blocker]
                if not isinstance(entry, dict):
                    raise BindingError(f"BAD_EVIDENCE_ENTRY:{blocker}")
                raw = _capture(evidence_path.parent, evidence_copy, entry.get("path"), blocker)
                _match(raw, entry.get("sha256"), blocker)
                details = _parse(raw, blocker).get("details")
                if not isinstance(details, dict):
                    raise BindingError(f"BAD_EVIDENCE_DETAILS:{blocker}")
                subject = _capture(
                    evidence_path.parent,
                    evidence_copy,
                    details.get("subject_path"),
                    f"subject:{blocker}",
                )
                _match(subject, details.get("subject_sha256"), f"subject:{blocker}")
                if blocker == "freeze_manifest_sha_recorded_externally":
                    record = _parse(subject, "external-freeze-record")
                    if record != {
                        "schema": _RECORD,
                        "freeze_manifest_sha256": expected_freeze_sha256,
                        "location": details.get("external_location"),
                    }:
                        raise BindingError("EXTERNAL_RECORD_SUBJECT_MISMATCH")
            return verify_evidence(receipts_path, frozen_path, now=now)
    except BindingError as error:
        return [str(error)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--freeze-sha256", required=True)
    parser.add_argument("--evidence-sha256", required=True)
    args = parser.parse_args(argv)
    issues = verify_draw_authority(
        args.freeze,
        args.evidence,
        expected_freeze_sha256=args.freeze_sha256,
        expected_evidence_sha256=args.evidence_sha256,
    )
    print(
        json.dumps(
            {
                "evidence_check": "BLOCKED" if issues else "6_OF_6_VERIFIED",
                "draw_performed": False,
                "release": "BLOCKED",
                "issues": issues,
            }
        )
    )
    return 2 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
