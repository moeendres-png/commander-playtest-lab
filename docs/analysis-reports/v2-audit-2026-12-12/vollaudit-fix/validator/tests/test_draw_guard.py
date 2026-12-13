"""Evidence-bound draw guard tests (fixtures generated in temp dirs only;
no evidence file that could clear a blocker is shipped in the package)."""
import copy
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "validator"))
from draw_guard import (DRAW_BLOCKERS, EXPECTED_VERDICT,  # noqa: E402
                        build_evidence_manifest, draw_guard, verify_evidence)

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
ISSUED = "2026-12-12T10:00:00Z"
CREATED = datetime(2026, 12, 12, 11, 0, tzinfo=timezone.utc)


def _sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


class EvidenceFixture:
    def __init__(self, root):
        self.root = pathlib.Path(root)
        self.freeze = self.root / "freeze-manifest.json"
        self.freeze.write_text(json.dumps({
            "schema": "V2_FREEZE_MANIFEST_LANE_C",
            "status": "FROZEN_DECISIONS_NOT_DRAWN",
            "sample_state": "NOT_DRAWN", "seed_read": False}))
        self.freeze_sha = hashlib.sha256(self.freeze.read_bytes()).hexdigest()
        details = {
            "owner_pilot_fresh_acceptance": {
                "scope": "pilot-fresh rater-blind wave-exposed diagnostic "
                         "pilot only",
                "production_release": False, "calibration_claim": False},
            "tasks_attested": {
                "tasks_sha256": _sha("tasks-key-bytes"),
                "task_counts": {"mechanics": 24, "pairs": 48, "edges": 12}},
            "registry_recount_hashed": {
                "registry_sha256": _sha("registry-bytes"),
                "pool_counts": {"tam": 400, "chulane": 380}},
            "anchor_criteria_hashed": {
                "anchor_criteria_sha256": _sha("anchor-criteria-bytes")},
            "external_audit_phase_a_pass": {
                "report_sha256": _sha("audit-report-bytes"),
                "phase": "A", "auditor": "external-auditor-1"},
            "freeze_manifest_sha_recorded_externally": {
                "external_location": "owner notebook entry 2026-12-12",
                "recorded_sha256": self.freeze_sha},
        }
        issuers = {
            "owner_pilot_fresh_acceptance": "owner",
            "tasks_attested": "tasks-attestor-1",
            "registry_recount_hashed": "registry-coordinator",
            "anchor_criteria_hashed": "anchor-coordinator",
            "external_audit_phase_a_pass": "external-auditor-1",
            "freeze_manifest_sha_recorded_externally": "coordinator",
        }
        self.paths = {}
        (self.root / "evidence").mkdir()
        for blocker in DRAW_BLOCKERS:
            doc = {"schema": "DRAW_EVIDENCE_V1", "blocker": blocker,
                   "verdict": EXPECTED_VERDICT[blocker],
                   "freeze_manifest_sha256": self.freeze_sha,
                   "issued_at": ISSUED, "issuer": issuers[blocker],
                   "details": details[blocker]}
            rel = f"evidence/{blocker}.json"
            (self.root / rel).write_text(json.dumps(doc, indent=2))
            self.paths[blocker] = rel
        self.manifest = build_evidence_manifest(
            self.root, self.freeze, self.paths, created_at=CREATED)
        self.manifest_path = self.root / "evidence-manifest.json"
        self.write_manifest()

    def write_manifest(self):
        self.manifest_path.write_text(json.dumps(self.manifest, indent=2))

    def rewrite_evidence(self, blocker, mutate, rehash=True):
        path = self.root / self.paths[blocker]
        doc = json.loads(path.read_text())
        mutate(doc)
        path.write_text(json.dumps(doc, indent=2))
        if rehash:
            self.manifest["evidence"][blocker]["sha256"] = \
                hashlib.sha256(path.read_bytes()).hexdigest()
            # keep manifest entry consistent where the doc is the source
            for field in ("issuer", "issued_at", "verdict"):
                if field in doc:
                    self.manifest["evidence"][blocker][field] = doc[field]
            self.write_manifest()

    def verify(self, **kw):
        return verify_evidence(self.manifest_path, self.freeze,
                               now=kw.pop("now", NOW), **kw)


class TestDrawGuard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fx = EvidenceFixture(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_evidence_clears_all_blockers(self):
        self.assertEqual(self.fx.verify(), [])

    def test_boolean_only_state_is_hard_stop(self):
        for state in ({}, {b: True for b in DRAW_BLOCKERS}, True, None):
            errs = draw_guard(state)
            self.assertTrue(any("BOOLEAN_STATE_REJECTED" in e for e in errs))
            for b in DRAW_BLOCKERS:
                self.assertTrue(any(b in e for e in errs), (state, errs))

    def test_boolean_entry_in_manifest_rejected(self):
        self.fx.manifest["evidence"]["tasks_attested"] = True
        self.fx.write_manifest()
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_BOOLEAN_ONLY:tasks_attested" in e
                            for e in errs), errs)

    def test_missing_evidence_file_blocks(self):
        (self.fx.root / self.fx.paths["anchor_criteria_hashed"]).unlink()
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_FILE_MISSING:anchor_criteria_hashed"
                            in e for e in errs), errs)

    def test_hash_mismatch_blocks(self):
        path = self.fx.root / self.fx.paths["tasks_attested"]
        path.write_text(path.read_text() + "\n")
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_HASH_MISMATCH:tasks_attested" in e
                            for e in errs), errs)

    def test_wrong_freeze_binding_in_entry_blocks(self):
        self.fx.manifest["evidence"]["tasks_attested"][
            "freeze_manifest_sha256"] = _sha("other-freeze")
        self.fx.write_manifest()
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_FREEZE_BINDING_MISMATCH:tasks_attested"
                            in e for e in errs), errs)

    def test_wrong_freeze_binding_in_doc_blocks(self):
        self.fx.rewrite_evidence(
            "registry_recount_hashed",
            lambda d: d.update(freeze_manifest_sha256=_sha("other")))
        errs = self.fx.verify()
        self.assertTrue(any(
            "EVIDENCE_DOC_FREEZE_BINDING_MISMATCH:registry_recount_hashed"
            in e for e in errs), errs)

    def test_freeze_manifest_changed_after_evidence_blocks(self):
        # Any change to the freeze manifest invalidates all bindings.
        obj = json.loads(self.fx.freeze.read_text())
        obj["status"] = "CHANGED"
        self.fx.freeze.write_text(json.dumps(obj))
        errs = self.fx.verify()
        self.assertTrue(any("FREEZE_BINDING_MISMATCH" in e for e in errs),
                        errs)

    def test_manifest_top_level_binding_mismatch_blocks(self):
        self.fx.manifest["freeze_manifest_sha256"] = _sha("nope")
        self.fx.write_manifest()
        self.assertTrue(any("EVIDENCE_MANIFEST_FREEZE_BINDING_MISMATCH" in e
                            for e in self.fx.verify()))

    def test_synthetic_evidence_blocks(self):
        self.fx.rewrite_evidence(
            "tasks_attested",
            lambda d: d["details"].update(synthetic=True))
        self.assertTrue(any("EVIDENCE_SYNTHETIC:tasks_attested" in e
                            for e in self.fx.verify()))

    def test_placeholder_text_blocks(self):
        self.fx.rewrite_evidence(
            "owner_pilot_fresh_acceptance",
            lambda d: d["details"].update(scope="<platzhalter>"))
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_PLACEHOLDER" in e for e in errs), errs)

    def test_zero_hash_placeholder_blocks(self):
        self.fx.manifest["evidence"]["anchor_criteria_hashed"]["sha256"] = \
            "0" * 64
        self.fx.write_manifest()
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_SHA_INVALID" in e for e in errs), errs)

    def test_missing_blocker_and_extra_blocker_block(self):
        del self.fx.manifest["evidence"]["tasks_attested"]
        self.fx.manifest["evidence"]["invented_blocker"] = {}
        self.fx.write_manifest()
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_BLOCKER_SET_MISMATCH" in e
                            for e in errs), errs)
        self.assertTrue(any("BLOCKER_OPEN:tasks_attested" in e
                            for e in errs), errs)

    def test_wrong_verdict_blocks(self):
        self.fx.rewrite_evidence(
            "external_audit_phase_a_pass",
            lambda d: d.update(verdict="FAIL"))
        errs = self.fx.verify()
        self.assertTrue(any("VERDICT_MISMATCH" in e for e in errs), errs)

    def test_owner_production_release_blocks(self):
        self.fx.rewrite_evidence(
            "owner_pilot_fresh_acceptance",
            lambda d: d["details"].update(production_release=True))
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_PRODUCTION_NOT_EXCLUDED" in e
                            for e in errs), errs)

    def test_recorded_sha_mismatch_blocks(self):
        self.fx.rewrite_evidence(
            "freeze_manifest_sha_recorded_externally",
            lambda d: d["details"].update(recorded_sha256=_sha("elsewhere")))
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_RECORDED_SHA_MISMATCH" in e
                            for e in errs), errs)

    def test_stale_evidence_blocks(self):
        later = datetime(2027, 2, 1, tzinfo=timezone.utc)
        errs = self.fx.verify(now=later)
        self.assertTrue(any("EVIDENCE_STALE" in e for e in errs), errs)
        self.assertTrue(any("EVIDENCE_MANIFEST_STALE" in e for e in errs),
                        errs)

    def test_future_issued_blocks(self):
        self.fx.rewrite_evidence(
            "tasks_attested",
            lambda d: d.update(issued_at="2026-12-13T10:00:00Z"))
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_ISSUED_IN_FUTURE" in e or
                            "EVIDENCE_ISSUED_AFTER_MANIFEST" in e
                            for e in errs), errs)

    def test_expired_evidence_blocks(self):
        def add_expiry(doc):
            doc["expires_at"] = "2026-12-12T11:30:00Z"
        self.fx.rewrite_evidence("anchor_criteria_hashed", add_expiry)
        self.fx.manifest["evidence"]["anchor_criteria_hashed"][
            "expires_at"] = "2026-12-12T11:30:00Z"
        self.fx.write_manifest()
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_EXPIRED" in e for e in errs), errs)

    def test_naive_timestamp_blocks(self):
        self.fx.rewrite_evidence(
            "tasks_attested",
            lambda d: d.update(issued_at="2026-12-12T10:00:00"))
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_ISSUED_AT_INVALID" in e
                            for e in errs), errs)

    def test_path_escape_blocks(self):
        self.fx.manifest["evidence"]["tasks_attested"]["path"] = \
            "../outside.json"
        self.fx.write_manifest()
        errs = self.fx.verify()
        self.assertTrue(any("PATH_ESCAPES_ROOT" in e for e in errs), errs)

    def test_absolute_path_blocks(self):
        self.fx.manifest["evidence"]["tasks_attested"]["path"] = \
            str(self.fx.root / self.fx.paths["tasks_attested"])
        self.fx.write_manifest()
        errs = self.fx.verify()
        self.assertTrue(any("PATH_ESCAPES_ROOT" in e for e in errs), errs)

    def test_same_file_for_two_blockers_blocks(self):
        self.fx.manifest["evidence"]["anchor_criteria_hashed"]["path"] = \
            self.fx.paths["tasks_attested"]
        self.fx.write_manifest()
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_FILE_REUSED" in e or
                            "EVIDENCE_HASH_MISMATCH" in e for e in errs),
                        errs)

    def test_audit_not_independent_blocks(self):
        self.fx.rewrite_evidence(
            "external_audit_phase_a_pass",
            lambda d: d.update(issuer="owner"))
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_AUDIT_NOT_INDEPENDENT" in e
                            for e in errs), errs)

    def test_issuer_mismatch_between_manifest_and_doc_blocks(self):
        self.fx.manifest["evidence"]["tasks_attested"]["issuer"] = "someone"
        self.fx.write_manifest()
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_DOC_ISSUER_MISMATCH" in e
                            for e in errs), errs)

    def test_extra_keys_block(self):
        self.fx.manifest["evidence"]["tasks_attested"]["note"] = "trust me"
        self.fx.write_manifest()
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_ENTRY_KEYS" in e for e in errs), errs)

    def test_subject_path_hash_verified_when_present(self):
        subject = self.fx.root / "evidence" / "tasks-key.json"
        subject.write_text('{"tasks": []}')
        good = hashlib.sha256(subject.read_bytes()).hexdigest()
        self.fx.rewrite_evidence(
            "tasks_attested",
            lambda d: d["details"].update(
                tasks_sha256=good, subject_path="evidence/tasks-key.json"))
        self.assertEqual(self.fx.verify(), [])
        subject.write_text('{"tasks": [1]}')  # subject changed afterwards
        errs = self.fx.verify()
        self.assertTrue(any("EVIDENCE_SUBJECT_HASH_MISMATCH" in e
                            for e in errs), errs)

    def test_already_drawn_freeze_manifest_blocks(self):
        # Rebind everything to a manifest that says the draw already
        # happened: still blocked.
        obj = json.loads(self.fx.freeze.read_text())
        obj["sample_state"] = "DRAWN"
        self.fx.freeze.write_text(json.dumps(obj))
        errs = self.fx.verify()
        self.assertTrue(any("FREEZE_MANIFEST_ALREADY_DRAWN" in e
                            for e in errs), errs)

    def test_missing_manifests_block(self):
        self.assertTrue(verify_evidence(self.fx.root / "nope.json",
                                        self.fx.freeze, now=NOW))
        self.assertTrue(verify_evidence(self.fx.manifest_path,
                                        self.fx.root / "nope.json", now=NOW))
        self.assertTrue(draw_guard(str(self.fx.manifest_path)))  # no freeze

    def test_build_manifest_requires_all_blockers(self):
        with self.assertRaises(ValueError):
            build_evidence_manifest(self.fx.root, self.fx.freeze,
                                    {"tasks_attested": "x.json"})


if __name__ == "__main__":
    unittest.main()
