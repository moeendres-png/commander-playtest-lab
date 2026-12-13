"""Check exact-byte integrity of a private rating freeze against an external pin."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import TypedDict

if __package__:
    from .rating_verification_common import VerificationError, _object
else:
    from rating_verification_common import VerificationError, _object

_ROLES = (
    "contract",
    "validator",
    "evaluator",
    "rule_facts",
    "draw_guard",
    "draw_guard_evidence",
    "audit_register",
    "pilot_plan",
    "blind_inputs",
)
_BINDINGS = ("draw_guard", "rule_facts", "blind_inputs")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_PATH_SEGMENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*")
_CHUNK_BYTES = 64 * 1024
_JSON_BYTES = 256 * 1024


class FreezeIntegrity(TypedDict):
    manifest_sha256: str
    artifact_sha256: dict[str, str]
    integrity: str
    semantics: str
    production_release: str


def _is_digest(value: object) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def _path(root: Path, path: str, role: str) -> Path:
    parts = path.split("/")
    if any(not _PATH_SEGMENT.fullmatch(part) or part.endswith(".") for part in parts):
        raise VerificationError("artifact_path", role)
    for part in parts:
        root /= part
        if root.is_symlink():
            raise VerificationError("artifact_path", role)
    if not root.is_file():
        raise VerificationError("artifact_path", role)
    return root


def _manifest(directory: Path, pin: str) -> dict[str, object]:
    if not _is_digest(pin):
        raise VerificationError("manifest_digest", "external pin")
    path = _path(directory, "freeze.json", "manifest")
    try:
        with path.open("rb") as handle:
            raw = handle.read(_JSON_BYTES + 1)
    except OSError:
        raise VerificationError("manifest_digest", "manifest") from None
    if len(raw) > _JSON_BYTES or hashlib.sha256(raw).hexdigest() != pin:
        raise VerificationError("manifest_digest", "manifest")
    manifest = _object(raw, "manifest")
    if (
        set(manifest) != {"schema_version", "artifacts"}
        or type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
        or not isinstance(artifacts := manifest["artifacts"], dict)
        or set(artifacts) != set(_ROLES)
    ):
        raise VerificationError("schema", "manifest")
    return artifacts


def _read_artifact(
    path: Path, role: str, expected_bytes: int, expected_hash: str
) -> tuple[str, bytes]:
    hasher = hashlib.sha256()
    count = 0
    captured = bytearray()
    keep_json = role == "draw_guard_evidence"
    if keep_json and expected_bytes > _JSON_BYTES:
        raise VerificationError("schema", role)
    try:
        with path.open("rb") as handle:
            while chunk := handle.read(_CHUNK_BYTES):
                count += len(chunk)
                if count > expected_bytes:
                    raise VerificationError("artifact_digest", role)
                hasher.update(chunk)
                if keep_json:
                    captured.extend(chunk)
    except OSError:
        raise VerificationError("artifact_digest", role) from None
    actual_hash = hasher.hexdigest()
    if count != expected_bytes or actual_hash != expected_hash:
        raise VerificationError("artifact_digest", role)
    return actual_hash, bytes(captured)


def verify_freeze(directory: Path, expected_manifest_sha256: str) -> FreezeIntegrity:
    """Verify role completeness, exact bytes and the draw-guard receipt binding.

    Keep the pin outside the package. Verify again after any transfer. The receipt
    ties the files together and carries no evidence of rules correctness or pilot success.
    """
    artifacts = _manifest(directory, expected_manifest_sha256)
    seen = {"freeze.json"}
    entries: dict[str, tuple[Path, int, str]] = {}
    for role in _ROLES:
        entry = artifacts[role]
        if (
            not isinstance(entry, dict)
            or set(entry) != {"path", "bytes", "sha256"}
            or not isinstance(name := entry["path"], str)
            or type(size := entry["bytes"]) is not int
            or size < 1
            or not _is_digest(digest := entry["sha256"])
        ):
            raise VerificationError("schema", role)
        key = name.casefold()
        if key in seen:
            raise VerificationError("artifact_path", role)
        seen.add(key)
        entries[role] = (_path(directory, name, role), size, digest)

    actual: dict[str, str] = {}
    receipt_raw = b""
    for role, (path, size, digest) in entries.items():
        actual[role], captured = _read_artifact(path, role, size, digest)
        if role == "draw_guard_evidence":
            receipt_raw = captured
    receipt = _object(receipt_raw, "draw_guard_evidence")
    if receipt != {f"{role}_sha256": actual[role] for role in _BINDINGS}:
        raise VerificationError("evidence_binding", "draw_guard_evidence")
    return {
        "manifest_sha256": expected_manifest_sha256,
        "artifact_sha256": actual,
        "integrity": "PASS",
        "semantics": "UNVERIFIED",
        "production_release": "BLOCKED",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Unpacked private rating freeze directory")
    parser.add_argument("--manifest-sha256", required=True, help="Pin from a separate trust source")
    args = parser.parse_args(argv)
    try:
        report = verify_freeze(args.directory, args.manifest_sha256)
    except VerificationError as error:
        parser.exit(2, f"Freeze verification failed ({error.code})\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
