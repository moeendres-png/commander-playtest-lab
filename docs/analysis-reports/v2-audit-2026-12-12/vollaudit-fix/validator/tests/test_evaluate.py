import copy
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "validator"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fixtures  # noqa: E402
from evaluate_v2 import (check_receipt, evaluate_run, icc_2_1,  # noqa: E402
                         make_receipt, normalize_family)


class EvaluateBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ctx = fixtures.build_run(pathlib.Path(self.tmp.name))
        self.run = self.ctx["run_dir"]

    def tearDown(self):
        self.tmp.cleanup()

    def evaluate(self, **kw):
        return evaluate_run(self.run, self.ctx["freeze_root"],
                            expected_freeze_sha256=self.ctx["freeze_sha256"],
                            **kw)

    def codes(self, result):
        return [i["code"] for i in result["issues"]]

    def edit_run(self, fn):
        run = fixtures.load_json(self.run / "run.json")
        fn(run)
        fixtures.write_json(self.run / "run.json", run)


class TestValidRun(EvaluateBase):
    def test_gate_pass_metrics_and_receipt(self):
        r = self.evaluate()
        self.assertEqual(r["issues"], [], r["issues"])
        self.assertTrue(r["gate_pass"], r["decks"])
        self.assertEqual(r["classification"],
                         "GATE_PASS_MANUAL_RELEASE_REQUIRED")
        self.assertEqual(r["release"], "BLOCKED_MANUAL_RELEASE_REVIEW")
        for deck in ("tam", "chulane"):
            m = r["decks"][deck]["metrics"]
            self.assertEqual(m["complete_triads"], 6)
            self.assertGreaterEqual(m["agreement_complete"]["icc_2_1"], 0.8)
            self.assertEqual(m["pairs"]["directed_n"], 4)
            self.assertEqual(m["pairs"]["tie_n"], 2)
            self.assertEqual(m["pairs"]["open_n"], 1)
        receipt = make_receipt(r, "2026-12-14T12:00:00Z")
        self.assertEqual(check_receipt(receipt, r).items, [])

    def test_icc_known_values(self):
        self.assertAlmostEqual(icc_2_1([[10, 10], [20, 20], [30, 30]]), 1.0)
        self.assertIsNone(icc_2_1([[50, 50], [50, 50]]))  # no variance
        self.assertIsNone(icc_2_1([[50, 60]]))             # n < 2
        # systematic rater offset must lower absolute-agreement ICC
        self.assertLess(icc_2_1([[10, 30], [20, 40], [30, 50], [40, 60]]), 0.9)

    def test_family_normalization(self):
        self.assertEqual(normalize_family("Anthropic", "Claude X"), "anthropic")
        self.assertEqual(normalize_family("Claude", ""), "anthropic")
        self.assertEqual(normalize_family("OpenAI", "GPT-5"), "openai")
        self.assertEqual(normalize_family("ChatGPT", ""), "openai")
        self.assertIsNone(normalize_family("unknown", "Claude X"))


class TestEvaluatorNegatives(EvaluateBase):
    def test_wrong_target_and_timing_pass_label_caught(self):
        # Typed answer wrong (target+timing) but audit label stays PASS.
        path = self.run / "raw/tam-rater-a-mechanics.jsonl"
        rows = fixtures.load_jsonl(path)
        rows[0]["answer"]["target"] = "player"
        rows[0]["answer"]["timing"] = "upkeep"
        fixtures.write_jsonl(path, rows)
        fixtures.refresh_bindings(self.run)
        r = self.evaluate()
        self.assertIn("PASS_LABEL_WRONG_VALUE", self.codes(r))
        self.assertFalse(r["gate_pass"])
        self.assertFalse(r["decks"]["tam"]["gates"]["mechanics"])

    def test_tie_only_strategy_fails_directed_gate(self):
        for rid in ("rater-a", "rater-b", "rater-c"):
            path = self.run / f"raw/tam-{rid}-pairs.jsonl"
            rows = fixtures.load_jsonl(path)
            for row in rows:
                row["choice"] = "TIE"
            fixtures.write_jsonl(path, rows)
        fixtures.refresh_bindings(self.run)
        r = self.evaluate()
        pairs = r["decks"]["tam"]["metrics"]["pairs"]
        self.assertTrue(all(p["directed_accuracy"] == 0 for p in pairs["per_rater"]))
        self.assertTrue(all(p["tie_accuracy"] == 1 for p in pairs["per_rater"]))
        self.assertFalse(r["decks"]["tam"]["gates"]["pairs"])
        self.assertFalse(r["gate_pass"])

    def test_pair_ab_coding_inversion(self):
        # Flip every directed choice A<->B for one rater: accuracy collapses
        # and strict-dominance inversions are recorded.
        path = self.run / "raw/chulane-rater-a-pairs.jsonl"
        rows = fixtures.load_jsonl(path)
        for row in rows:
            if row["choice"] in ("A", "B"):
                row["choice"] = "B" if row["choice"] == "A" else "A"
        fixtures.write_jsonl(path, rows)
        fixtures.refresh_bindings(self.run)
        r = self.evaluate()
        self.assertTrue(r["decks"]["chulane"]["metrics"]["pairs"]["inversions"])
        self.assertFalse(r["decks"]["chulane"]["gates"]["pairs"])

    def test_retest_parallel_and_too_early(self):
        def fn(run):
            out = run["raters"]["tam"][0]["outputs"]["retest"]
            out["started_utc"] = "2026-12-12T10:30:00Z"  # during pilot
            out["ended_utc"] = "2026-12-12T11:30:00Z"
        self.edit_run(fn)
        r = self.evaluate()
        self.assertIn("RETEST_NOT_SEPARATED", self.codes(r))
        self.assertFalse(r["gate_pass"])

    def test_retest_missing_time_evidence(self):
        def fn(run):
            run["raters"]["tam"][0]["outputs"]["retest"]["started_utc"] = None
        self.edit_run(fn)
        self.assertIn("MISSING_TIME_EVIDENCE", self.codes(self.evaluate()))

    def test_duplicate_session(self):
        def fn(run):
            run["raters"]["tam"][1]["outputs"]["pilot"]["session_id"] = \
                run["raters"]["tam"][0]["outputs"]["pilot"]["session_id"]
        self.edit_run(fn)
        self.assertIn("DUPLICATE_SESSION", self.codes(self.evaluate()))

    def test_alias_family_not_second_family(self):
        def fn(run):
            # rater-b claims "Claude" family with a Claude model: alias of
            # rater-a's Anthropic, so tam drops to 2 canonical families and
            # the alias is flagged; make rater-c unknown too -> gate fails.
            run["raters"]["tam"][1].update(family="Claude",
                                           model_name="Claude Example")
            run["raters"]["tam"][2].update(family="unknown",
                                           family_evidence="")
        self.edit_run(fn)
        r = self.evaluate()
        self.assertIn("FAMILY_ALIAS", self.codes(r))
        self.assertIn("FAMILY_UNVERIFIED", self.codes(r))
        self.assertFalse(r["decks"]["tam"]["gates"]["family_diversity"])
        self.assertFalse(r["gate_pass"])

    def test_single_family_is_diagnostic_not_pass(self):
        def fn(run):
            for deck in run["raters"].values():
                for rater in deck:
                    rater.update(family="Anthropic", model_name="Claude Example")
        self.edit_run(fn)
        r = self.evaluate()
        self.assertFalse(r["gate_pass"])
        self.assertFalse(r["decks"]["tam"]["gates"]["family_diversity"])

    def test_hash_mismatch_raw_file(self):
        path = self.run / "raw/tam-rater-a-pilot.jsonl"
        path.write_text(path.read_text() + "\n", encoding="utf-8")
        r = self.evaluate()  # no refresh: binding must break
        self.assertIn("HASH_MISMATCH", self.codes(r))
        self.assertFalse(r["gate_pass"])

    def test_missing_rater_fails_closed(self):
        def fn(run):
            run["raters"]["tam"] = run["raters"]["tam"][:2]
        self.edit_run(fn)
        r = self.evaluate()
        self.assertIn("RATER_COUNT", self.codes(r))
        self.assertEqual(r["classification"], "FAIL_CLOSED")
        self.assertFalse(r["gate_pass"])

    def test_default_contract_rejects_small_pilot(self):
        # Removing the small-contract overrides must fail against the strict
        # defaults (48 pilot / 44 triads), not silently pass a preflight.
        def fn(run):
            run["contract"] = {"schema": "EVALUATION_CONTRACT_V2",
                               "model_ids": fixtures.MODEL_IDS}
        self.edit_run(fn)
        r = self.evaluate()
        self.assertIn("PILOT_N", self.codes(r))
        self.assertFalse(r["decks"]["tam"]["gates"]["agreement"])
        self.assertFalse(r["gate_pass"])

    def test_semantic_fail_label_blocks(self):
        audit_path = self.run / "audit/tam-rater-a.json"
        audit = fixtures.load_json(audit_path)
        first = next(iter(audit["labels"]["pilot"]))
        audit["labels"]["pilot"][first] = "FAIL"
        fixtures.write_json(audit_path, audit)
        fixtures.refresh_bindings(self.run)
        r = self.evaluate()
        self.assertFalse(r["decks"]["tam"]["gates"]["semantic_no_fail"])
        self.assertEqual(r["decks"]["tam"]["metrics"]["complete_triads"], 5)
        self.assertFalse(r["gate_pass"])

    def test_self_audit_rejected(self):
        audit_path = self.run / "audit/tam-rater-a.json"
        audit = fixtures.load_json(audit_path)
        audit["reviewer"] = "rater-a"
        fixtures.write_json(audit_path, audit)
        fixtures.refresh_bindings(self.run)
        self.assertIn("AUDIT_NOT_INDEPENDENT", self.codes(self.evaluate()))

    def test_no_freeze_fails_closed(self):
        r = evaluate_run(self.run)
        self.assertIn("FREEZE_MISSING", self.codes(r))
        self.assertFalse(r["gate_pass"])

    def test_path_escape_rejected(self):
        def fn(run):
            run["raters"]["tam"][0]["outputs"]["pilot"]["file"] = "../outside.jsonl"
        self.edit_run(fn)
        self.assertIn("PATH_ESCAPE", self.codes(self.evaluate()))

    def test_receipt_tamper_detected(self):
        r = self.evaluate()
        receipt = make_receipt(r, "2026-12-14T12:00:00Z")
        tampered = copy.deepcopy(receipt)
        tampered["result"]["gate_pass"] = False
        codes = check_receipt(tampered, r).codes()
        self.assertIn("RECEIPT_DIGEST", codes)
        self.assertIn("RECEIPT_BINDING", codes)

    def test_receipt_binds_raw_hashes(self):
        r1 = self.evaluate()
        receipt = make_receipt(r1, "2026-12-14T12:00:00Z")
        # change a raw answer (still valid) -> receipt no longer verifies
        path = self.run / "raw/tam-rater-a-pairs.jsonl"
        rows = fixtures.load_jsonl(path)
        rows[-1]["reason"] = "Changed reasoning for the open pair."
        fixtures.write_jsonl(path, rows)
        fixtures.refresh_bindings(self.run)
        r2 = self.evaluate()
        self.assertIn("RECEIPT_BINDING", check_receipt(receipt, r2).codes())


if __name__ == "__main__":
    unittest.main()
