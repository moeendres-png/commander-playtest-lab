"""Synthetic freeze-integrity fixtures; no semantic or pilot evidence is asserted."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from scripts.analysis.rating_freeze_verify import verify_freeze
from scripts.analysis.rating_verification_common import VerificationError

ROLES = (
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


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _seal(directory: Path, manifest: dict) -> str:
    raw = json.dumps(manifest, sort_keys=True).encode("utf-8")
    (directory / "freeze.json").write_bytes(raw)
    return _hash(raw)


@pytest.fixture
def frozen(tmp_path: Path):
    artifacts = {}
    for role in ROLES:
        if role == "draw_guard_evidence":
            continue
        data = f"synthetic payload for {role}\n".encode()
        name = f"{role}.txt"
        (tmp_path / name).write_bytes(data)
        artifacts[role] = {"path": name, "sha256": _hash(data), "bytes": len(data)}
    evidence = json.dumps(
        {
            "draw_guard_sha256": artifacts["draw_guard"]["sha256"],
            "rule_facts_sha256": artifacts["rule_facts"]["sha256"],
            "blind_inputs_sha256": artifacts["blind_inputs"]["sha256"],
        },
        sort_keys=True,
    ).encode()
    (tmp_path / "evidence.json").write_bytes(evidence)
    artifacts["draw_guard_evidence"] = {
        "path": "evidence.json",
        "sha256": _hash(evidence),
        "bytes": len(evidence),
    }
    manifest = {"schema_version": 1, "artifacts": artifacts}
    return tmp_path, manifest, _seal(tmp_path, manifest)


def test_valid_synthetic_freeze_proves_integrity_only(frozen):
    directory, manifest, pin = frozen
    result = verify_freeze(directory, pin)
    assert result == {
        "manifest_sha256": pin,
        "artifact_sha256": {role: entry["sha256"] for role, entry in manifest["artifacts"].items()},
        "integrity": "PASS",
        "semantics": "UNVERIFIED",
        "production_release": "BLOCKED",
    }


def test_external_pin_must_match(frozen):
    directory, _, _ = frozen
    with pytest.raises(VerificationError) as error:
        verify_freeze(directory, "0" * 64)
    assert error.value.code == "manifest_digest"


def test_missing_required_role_is_refused(frozen):
    directory, manifest, _ = frozen
    del manifest["artifacts"]["pilot_plan"]
    with pytest.raises(VerificationError) as error:
        verify_freeze(directory, _seal(directory, manifest))
    assert error.value.code == "schema"


def test_duplicate_json_keys_are_refused(frozen):
    directory, _, _ = frozen
    raw = b'{"schema_version":1,"schema_version":1,"artifacts":{}}'
    (directory / "freeze.json").write_bytes(raw)
    with pytest.raises(VerificationError) as error:
        verify_freeze(directory, _hash(raw))
    assert error.value.code == "schema"


def test_parent_traversal_is_refused(frozen):
    directory, manifest, _ = frozen
    manifest["artifacts"]["contract"]["path"] = "../outside.txt"
    with pytest.raises(VerificationError) as error:
        verify_freeze(directory, _seal(directory, manifest))
    assert error.value.code == "artifact_path"


def test_duplicate_artifact_path_is_refused(frozen):
    directory, manifest, _ = frozen
    manifest["artifacts"]["contract"]["path"] = manifest["artifacts"]["validator"]["path"]
    with pytest.raises(VerificationError) as error:
        verify_freeze(directory, _seal(directory, manifest))
    assert error.value.code == "artifact_path"


def test_symlink_artifact_is_refused(frozen):
    directory, manifest, _ = frozen
    (directory / "link.txt").symlink_to(directory / "contract.txt")
    manifest["artifacts"]["contract"]["path"] = "link.txt"
    with pytest.raises(VerificationError) as error:
        verify_freeze(directory, _seal(directory, manifest))
    assert error.value.code == "artifact_path"


def test_changed_artifact_bytes_are_refused(frozen):
    directory, _, pin = frozen
    (directory / "contract.txt").write_bytes(b"altered")
    with pytest.raises(VerificationError) as error:
        verify_freeze(directory, pin)
    assert error.value.code == "artifact_digest"


@pytest.mark.parametrize("role", ["draw_guard", "rule_facts", "blind_inputs"])
def test_resealed_payload_splice_cannot_reuse_old_receipt(frozen, role):
    directory, manifest, _ = frozen
    changed = b"different synthetic payload\n"
    (directory / f"{role}.txt").write_bytes(changed)
    manifest["artifacts"][role].update(sha256=_hash(changed), bytes=len(changed))
    with pytest.raises(VerificationError) as error:
        verify_freeze(directory, _seal(directory, manifest))
    assert error.value.code == "evidence_binding"
