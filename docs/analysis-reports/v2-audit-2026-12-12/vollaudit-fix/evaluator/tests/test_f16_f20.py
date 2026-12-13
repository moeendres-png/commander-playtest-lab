import copy, hashlib, json, pathlib, shutil, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from fixtures_stage import build_run, build_evidence, synthetic_pool, refresh, NOW
from evaluate_v2 import evaluate_run
from draw_guard import draw_guard, verify_evidence, DRAW_BLOCKERS
from draw_builder import build_stage1, build_stage2, replace_from_reserve, DrawBlocked
from freeze_unified import build_manifest, verify_manifest, sha256_bytes

MANIFEST = ROOT / "freeze-manifest.unified.json"
FREEZE_SHA = sha256_bytes(MANIFEST.read_bytes())
SEED = "SYNTHETIC-SEED-lane-b-test"
COMMIT = hashlib.sha256(SEED.encode()).hexdigest()
# Komponenten-Bytes als Subjekte (Komponenten-Bindung des Guards)
SUBJECTS = {
    "owner_pilot_fresh_acceptance": (ROOT / "evidence/owner-acceptance.md").read_bytes(),
    "tasks_attested": (ROOT / "evidence/tasks-key.json").read_bytes(),
    "registry_recount_hashed": (ROOT / "evidence/registry-recount.json").read_bytes(),
    "anchor_criteria_hashed": (ROOT / "evidence/anchor-criteria.md").read_bytes(),
    "external_audit_phase_a_pass": (ROOT / "evidence/external-audit-phase-a.md").read_bytes(),
}

class Tmp(unittest.TestCase):
    def setUp(self):
        (ROOT / "work" / "tmp").mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT / "work" / "tmp")
        self.root = pathlib.Path(self.tmp.name)
    def tearDown(self): self.tmp.cleanup()

class TestF16Guard(Tmp):
    def ev(self): return build_evidence(self.root / "ev", MANIFEST, SUBJECTS)
    def test_booleans_blocked(self):
        for state in ({}, {b: True for b in DRAW_BLOCKERS}, True, None):
            errs = draw_guard(state)
            self.assertTrue(any("BOOLEAN_STATE_REJECTED" in e for e in errs))
            for b in DRAW_BLOCKERS:
                self.assertTrue(any(b in e for e in errs))
    def test_empty_blocked_6(self):  # F15 erhalten
        errs = draw_guard(self.root / "nope.json", MANIFEST)
        for b in DRAW_BLOCKERS: self.assertTrue(any(b in e for e in errs))
    def test_valid_6_of_6_clears(self):
        self.assertEqual(verify_evidence(self.ev(), MANIFEST, now=NOW), [])
    def test_5_of_6_blocked(self):
        m = self.ev(); doc = json.loads(m.read_text())
        del doc["evidence"]["tasks_attested"]; m.write_text(json.dumps(doc))
        errs = verify_evidence(m, MANIFEST, now=NOW)
        self.assertTrue(any("tasks_attested" in e for e in errs), errs)
    def test_subject_file_missing_blocked(self):
        m = self.ev()
        (self.root / "ev/subjects/tasks_attested.bin").unlink()
        errs = verify_evidence(m, MANIFEST, now=NOW)
        self.assertTrue(any("EVIDENCE_SUBJECT_MISSING" in e for e in errs), errs)
    def test_subject_hash_mismatch_blocked(self):
        m = self.ev()
        (self.root / "ev/subjects/registry_recount_hashed.bin").write_bytes(b"tampered")
        errs = verify_evidence(m, MANIFEST, now=NOW)
        self.assertTrue(any("SUBJECT_HASH_MISMATCH" in e for e in errs), errs)
    def test_subject_not_freeze_component_blocked(self):
        # Subjektdatei existiert+Hash stimmt, ist aber nicht die gebundene Komponente
        subjects = dict(SUBJECTS); subjects["tasks_attested"] = b"other tasks bytes"
        m = build_evidence(self.root / "ev2", MANIFEST, subjects)
        errs = verify_evidence(m, MANIFEST, now=NOW)
        self.assertTrue(any("SUBJECT_NOT_FREEZE_COMPONENT" in e for e in errs), errs)
    def test_self_attestation_blocked(self):
        m = self.ev()
        p = self.root / "ev/evidence/external_audit_phase_a_pass.json"
        doc = json.loads(p.read_text()); doc["issuer"] = "owner-1"
        p.write_text(json.dumps(doc, indent=2))
        man = json.loads(m.read_text())
        man["evidence"]["external_audit_phase_a_pass"]["issuer"] = "owner-1"
        man["evidence"]["external_audit_phase_a_pass"]["sha256"] = \
            sha256_bytes(p.read_bytes())
        m.write_text(json.dumps(man))
        errs = verify_evidence(m, MANIFEST, now=NOW)
        self.assertTrue(any("NOT_INDEPENDENT" in e or "NOT_DISTINCT" in e
                            for e in errs), errs)
    def test_wrong_freeze_binding_blocked(self):
        m = self.ev(); other = self.root / "other.json"
        other.write_text('{"schema":"X","sample_state":"NOT_DRAWN"}')
        self.assertTrue(verify_evidence(m, other, now=NOW))

class TestEvaluator(Tmp):
    def run_stage(self, stage="pilot", sha=FREEZE_SHA, freeze_root=ROOT):
        rd = build_run(self.root / stage, stage)
        return rd, evaluate_run(rd, freeze_root, sha)
    def test_f17_frozen_contract_accepted_both_stages(self):
        for stage in ("preflight", "pilot"):
            _, r = self.run_stage(stage)
            self.assertTrue(r["gate_pass"], (stage, r["issues"][:5]))
            self.assertEqual(r["classification"],
                "PILOT_RELIABILITY_DIAGNOSTIC_PILOT_FRESH_WAVE_EXPOSED_NO_FULL_RELEASE_G12_NOT_ESTABLISHED")
            self.assertEqual(r["release"], "BLOCKED_MANUAL_RELEASE_REVIEW")
    def test_f18_missing_external_hash_no_pass(self):
        rd = build_run(self.root / "p", "pilot")
        for sha in (None, "", "0" * 64):
            r = evaluate_run(rd, ROOT, sha)
            self.assertFalse(r["gate_pass"], sha)
            self.assertTrue(any("EXTERNAL_FREEZE_HASH" in i for i in r["issues"]))
    def test_f19_threshold_drift_rejected(self):
        # Kopie des Freeze-Baums, Schwelle gesenkt -> Hash-Mismatch, kein PASS
        fake = self.root / "freeze"; shutil.copytree(
            ROOT, fake, ignore=shutil.ignore_patterns(
                "work", "tests", "__pycache__", "*.zip", "REPORT.md"))
        cpath = fake / "contract/05-evaluation-contract.frozen.json"
        c = json.loads(cpath.read_text()); c["pilot"]["icc_min"] = 0
        c["min_families"] = 0; c["allow_undetermined_controls"] = True
        cpath.write_text(json.dumps(c, indent=2))
        rd = build_run(self.root / "p", "pilot")
        r = evaluate_run(rd, fake, FREEZE_SHA)
        self.assertFalse(r["gate_pass"])
        self.assertTrue(any("HASH_MISMATCH" in i or "NOT_HASH_BOUND" in i
                            for i in r["issues"]), r["issues"][:5])
        # Neuer Manifest-Hash != alter externer Hash
        new_sha = sha256_bytes(json.dumps(build_manifest(fake)).encode())
        self.assertNotEqual(new_sha, FREEZE_SHA)
    def test_f19_run_inline_override_rejected(self):
        rd, _ = self.run_stage()
        run = json.loads((rd / "run.json").read_text())
        run["contract"] = {"icc_min": 0}
        (rd / "run.json").write_text(json.dumps(run))
        r = evaluate_run(rd, ROOT, FREEZE_SHA)
        self.assertFalse(r["gate_pass"])
        self.assertTrue(any("RUN_KEYS" in i for i in r["issues"]))
    def test_f20_missing_ghol_no_pass(self):
        rd, _ = self.run_stage()
        run = json.loads((rd / "run.json").read_text())
        del run["decks"]["tam"]["raters"][0]["outputs"]["ghol"]
        (rd / "run.json").write_text(json.dumps(run))
        r = evaluate_run(rd, ROOT, FREEZE_SHA)
        self.assertFalse(r["gate_pass"]); self.assertFalse(r["decks"]["tam"]["gates"]["ghol"])
    def test_f20_ghol_rows_truncated_no_pass(self):
        rd, _ = self.run_stage()
        p = rd / "raw/tam-rater-a-ghol.jsonl"
        lines = p.read_text().splitlines(); p.write_text("\n".join(lines[:10]) + "\n")
        # Audit-Labels anpassen, damit nur G_hol-Gate faellt
        ap = rd / "audit/tam-rater-a.json"; audit = json.loads(ap.read_text())
        keep = {json.loads(l)["oracle_id"] for l in lines[:10]}
        audit["labels"]["ghol"] = {k: v for k, v in audit["labels"]["ghol"].items()
                                   if k in keep}
        ap.write_text(json.dumps(audit)); refresh(rd)
        r = evaluate_run(rd, ROOT, FREEZE_SHA)
        self.assertFalse(r["gate_pass"]); self.assertFalse(r["decks"]["tam"]["gates"]["ghol"])
    def test_f20_missing_anchors_no_pass(self):
        rd, _ = self.run_stage()
        run = json.loads((rd / "run.json").read_text())
        del run["decks"]["chulane"]["anchors"]
        (rd / "run.json").write_text(json.dumps(run))
        r = evaluate_run(rd, ROOT, FREEZE_SHA)
        self.assertFalse(r["gate_pass"])
        self.assertFalse(r["decks"]["chulane"]["gates"]["anchors"])
    def test_anchor_denominator_48(self):
        _, r = self.run_stage()
        for d in ("tam", "chulane"):
            self.assertEqual(r["decks"][d]["metrics"]["pilot_denominator"], 48)
            self.assertEqual(r["decks"][d]["metrics"]["ghol_rows"], 72)
            self.assertEqual(r["decks"][d]["metrics"]["anchors"],
                             {"n": 12, "weak": 6, "strong": 6})
    def test_invented_family_counts_zero(self):
        rd, _ = self.run_stage()
        run = json.loads((rd / "run.json").read_text())
        run["decks"]["tam"]["raters"][0]["family"] = "InventedAI"
        run["decks"]["tam"]["raters"][1]["family"] = "OpenAI"
        run["decks"]["tam"]["raters"][1]["model_name"] = "Claude X"  # Konflikt
        (rd / "run.json").write_text(json.dumps(run))
        r = evaluate_run(rd, ROOT, FREEZE_SHA)
        self.assertFalse(r["gate_pass"])
        self.assertEqual(r["decks"]["tam"]["metrics"]["families"], {"Google": ["rater-c"]})

class TestUnifiedFreeze(Tmp):
    def test_manifest_verifies_and_binds_all_roles(self):
        m = json.loads(MANIFEST.read_text())
        self.assertEqual(verify_manifest(ROOT, m), [])
        for role in ("validator", "evaluator", "rules", "contract",
                     "evidence_index", "draw_guard", "draw_builder"):
            self.assertIn(role, m["components"])
        self.assertEqual(len(m["draw_blockers_open"]), 6)
        self.assertEqual(m["sample_state"], "NOT_DRAWN"); self.assertFalse(m["seed_read"])
    def test_component_tamper_detected(self):
        fake = self.root / "freeze"; shutil.copytree(
            ROOT, fake, ignore=shutil.ignore_patterns(
                "work", "tests", "__pycache__", "*.zip", "REPORT.md"))
        (fake / "evaluate_v2.py").write_text("# tampered\n")
        errs = verify_manifest(fake, json.loads(MANIFEST.read_text()))
        self.assertTrue(any("evaluator" in e for e in errs), errs)

class TestDrawBuilder(Tmp):
    def setUp(self):
        super().setUp()
        self.ev = build_evidence(self.root / "ev", MANIFEST, SUBJECTS)
        self.pool = synthetic_pool()
    def stage1(self, out="s1.json", **kw):
        return build_stage1(self.pool, kw.pop("seed", SEED),
                            kw.pop("commit", COMMIT), self.ev, MANIFEST,
                            self.root / out)
    def test_stage1_and_stage2_synthetic(self):
        r1 = self.stage1()
        for d in ("tam", "chulane"):
            self.assertEqual(len(r1["decks"][d]["preflight_cards"]), 12)
        all_ids = [i for d in r1["decks"].values() for i in d["preflight_cards"]]
        self.assertEqual(len(all_ids), len(set(all_ids)))
        pf = {"stage": "preflight", "gate_pass": True, "issues": [],
              "freeze_manifest_sha256": FREEZE_SHA}
        pfp = self.root / "pf.json"; pfp.write_text(json.dumps(pf))
        r2 = build_stage2(self.pool, SEED, COMMIT, self.ev, MANIFEST,
                          self.root / "s1.json", pfp, self.root / "s2.json")
        for d in ("tam", "chulane"):
            v = r2["decks"][d]
            self.assertEqual((len(v["pilot_cards"]), len(v["anchors"]["weak"]),
                              len(v["anchors"]["strong"]), len(v["retest_cards"])),
                             (48, 6, 6, 12))
            self.assertTrue(set(v["retest_cards"]) <= set(v["pilot_cards"]))
            self.assertFalse(set(v["pilot_cards"]) &
                             set(r1["decks"][d]["preflight_cards"]))
            self.assertEqual(len(r2["rater_packet_ids"][d]), 60)
        blob = json.dumps(r2["rater_packet_ids"])
        self.assertNotIn("weak", blob); self.assertNotIn(SEED, blob)
    def test_guard_blocks_without_evidence(self):
        with self.assertRaises(DrawBlocked):
            build_stage1(self.pool, SEED, COMMIT, self.root / "none.json",
                         MANIFEST, self.root / "x.json")
    def test_seed_commitment_mismatch(self):
        with self.assertRaises(DrawBlocked): self.stage1(commit="a" * 64)
    def test_real_pool_and_real_seed_refused(self):
        pool = copy.deepcopy(self.pool); pool["synthetic"] = False
        with self.assertRaises(DrawBlocked):
            build_stage1(pool, SEED, COMMIT, self.ev, MANIFEST, self.root / "x.json")
        with self.assertRaises(DrawBlocked):
            self.stage1(seed="real-seed-value",
                        commit=hashlib.sha256(b"real-seed-value").hexdigest())
    def test_repeat_output_refused(self):
        self.stage1()
        with self.assertRaises(DrawBlocked): self.stage1()
    def test_stage2_requires_preflight_pass(self):
        self.stage1()
        pf = {"stage": "preflight", "gate_pass": False, "issues": ["x"],
              "freeze_manifest_sha256": FREEZE_SHA}
        pfp = self.root / "pf.json"; pfp.write_text(json.dumps(pf))
        with self.assertRaises(DrawBlocked):
            build_stage2(self.pool, SEED, COMMIT, self.ev, MANIFEST,
                         self.root / "s1.json", pfp, self.root / "s2.json")
    def test_replacement_only_from_reserve(self):
        r1 = self.stage1()
        drawn = r1["decks"]["tam"]["preflight_cards"][0]
        new = replace_from_reserve(r1, "tam", drawn)
        self.assertTrue(new.startswith("SYN-")); self.assertNotEqual(new, drawn)
        with self.assertRaises(DrawBlocked):
            replace_from_reserve(r1, "tam", "SYN-foreign-id")

if __name__ == "__main__":
    unittest.main()
