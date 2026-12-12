"""Synthetic authority bindings; no real task key or draw."""

import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from fixtures_stage import NOW, build_evidence  # noqa: E402
from freeze_successor import COMPONENTS, build_successor  # noqa: E402
from freeze_unified import sha256_bytes  # noqa: E402
from verify_authority import verify_draw_authority  # noqa: E402


def write_json(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True), encoding="utf-8")


def digest(path):
    return sha256_bytes(path.read_bytes())


class TestVerifyAuthority(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.frozen = self.root / "freeze"
        self.frozen.mkdir()
        for role, (relative, _) in COMPONENTS.items():
            target = self.frozen / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(f"synthetic component {role}\n".encode())
        self.freeze = self.frozen / "freeze-manifest.unified.json"
        write_json(self.freeze, build_successor(self.frozen))
        self.freeze_pin = digest(self.freeze)
        record = {
            "schema": "V2_EXTERNAL_FREEZE_RECORD_V1",
            "freeze_manifest_sha256": self.freeze_pin,
            "location": "external record 2026-12-12",
        }
        roles = {
            "owner_pilot_fresh_acceptance": "evidence_owner",
            "tasks_attested": "evidence_tasks",
            "registry_recount_hashed": "evidence_registry",
            "anchor_criteria_hashed": "evidence_anchor_criteria",
            "external_audit_phase_a_pass": "evidence_external_audit",
        }
        subjects = {
            key: (self.frozen / COMPONENTS[role][0]).read_bytes() for key, role in roles.items()
        }
        subjects["freeze_manifest_sha_recorded_externally"] = json.dumps(record).encode()
        self.evidence = build_evidence(self.root / "evidence", self.freeze, subjects)
        self.evidence_pin = digest(self.evidence)

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, freeze_pin=None, evidence_pin=None):
        return verify_draw_authority(
            self.freeze,
            self.evidence,
            expected_freeze_sha256=self.freeze_pin if freeze_pin is None else freeze_pin,
            expected_evidence_sha256=self.evidence_pin if evidence_pin is None else evidence_pin,
            now=NOW,
        )

    def test_synthetic_six_of_six(self):
        self.assertEqual(self.check(), [])

    def test_resealed_foreign_freeze_missing_a_role(self):
        manifest = json.loads(self.freeze.read_bytes())
        del manifest["components"]["validator"]
        payload = {key: value for key, value in manifest.items() if key != "manifest_digest"}
        manifest["manifest_digest"] = sha256_bytes(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        )
        write_json(self.freeze, manifest)
        self.assertEqual(self.check(freeze_pin=digest(self.freeze)), ["UNIFIED_FREEZE_REQUIRED"])

    def test_both_pins_required_and_checked(self):
        for label in ("freeze", "evidence"):
            for supplied, expected in (("", "TRUSTED_HASH_REQUIRED"), ("1" * 64, "HASH_MISMATCH")):
                self.assertEqual(self.check(**{f"{label}_pin": supplied}), [f"{expected}:{label}"])

    def test_changed_bound_component_rejected(self):
        (self.frozen / COMPONENTS["validator"][0]).write_bytes(b"changed synthetic component")
        self.assertTrue(
            any(
                "UNIFIED_FREEZE_COMPONENT_HASH_MISMATCH:validator" in issue
                for issue in self.check()
            )
        )

    def test_rehashed_hash_claim_is_not_external_record(self):
        manifest = json.loads(self.evidence.read_bytes())
        entry = manifest["evidence"]["freeze_manifest_sha_recorded_externally"]
        receipt_path = self.evidence.parent / entry["path"]
        receipt = json.loads(receipt_path.read_bytes())
        subject = self.evidence.parent / receipt["details"]["subject_path"]
        write_json(subject, {"freeze_manifest_sha256": self.freeze_pin})
        receipt["details"]["subject_sha256"] = digest(subject)
        write_json(receipt_path, receipt)
        entry["sha256"] = digest(receipt_path)
        write_json(self.evidence, manifest)
        self.assertEqual(
            self.check(evidence_pin=digest(self.evidence)), ["EXTERNAL_RECORD_SUBJECT_MISMATCH"]
        )

    def test_duplicate_manifest_key_rejected_even_with_pin(self):
        raw = b'{"schema":"a","schema":"b"}'
        self.freeze.write_bytes(raw)
        self.assertEqual(self.check(freeze_pin=sha256_bytes(raw)), ["INVALID_JSON:freeze"])
