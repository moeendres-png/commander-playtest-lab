"""Tests for the SYNTHETIC rating-readiness dry run.

Every number here is synthetic. The tests pin the pipeline wiring
(Validator -> Sampler -> Harness), the honest UNKNOWN/HOLD outcomes
for the not-yet-drawable scope, and that no gate floor is lowered.
Run: python3 -m unittest test_dry_run_synthetic -v
"""

import json
import unittest

import dry_run_synthetic as dry

B_TEST = 200  # non-primary bootstrap for test speed; labelled as such


class TestDryRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = dry.run(B_TEST)

    def test_labelled_synthetic_and_blocked(self):
        self.assertIn("SYNTHETIC", self.out["label"])
        self.assertEqual(self.out["production"], "BLOCKED")
        self.assertEqual(self.out["pilot"], "NOT_RUN")
        self.assertEqual(self.out["calibration"], "NOT_ESTABLISHED")

    def test_validator_classes_known_positive(self):
        # 1600 synthetic records, pattern 5/7/4/4 per 20.
        self.assertEqual(self.out["validator"]["records_evaluated"], 1600)
        self.assertEqual(
            self.out["validator"]["delta_class_counts"],
            {
                "DELTA_NEG": 320,
                "DELTA_POS": 320,
                "DELTA_UNKNOWN": 400,
                "DELTA_ZERO": 560,
            },
        )
        self.assertEqual(self.out["validator"]["blind_only_share"], 0.25)

    def test_sampler_stage_sizes_and_disjointness(self):
        self.assertEqual(self.out["sampler"]["drawn_total"], 624)
        self.assertEqual(self.out["sampler"]["drawn_distinct_oracle_ids"], 624)
        for ctx in self.out["harness"].values():
            self.assertEqual(
                ctx["drawn_n"],
                {"calibration": 120, "holdout": 120, "method": 48, "rule": 24},
            )
            self.assertEqual(ctx["pairs_n"], 60)
            self.assertEqual(ctx["retest_n"], 12)

    def test_scope_beyond_br3_6p_holds(self):
        for cell in ("B4x6P", "B5x6P", "B5x5P", "B3x5P", "B2x6P"):
            self.assertTrue(self.out["scope_probe"][cell].startswith("HOLD"), cell)
        self.assertIn("no claim", self.out["scope_probe"]["validator_BR5x5P_record"])

    def test_harness_gates_on_drawn_ids(self):
        for ctx in self.out["harness"].values():
            self.assertEqual(ctx["icc_g1"]["status"], "PASS")
            self.assertEqual(ctx["icc_g1"]["n_complete"], 120)
            self.assertFalse(ctx["icc_g1"]["primary_B"])  # B=200 labelled
            self.assertEqual(ctx["agreement_g2_g3"]["ge15"], "0/360")
            self.assertEqual(ctx["g7_method_completeness"]["complete"], "48/48")
            self.assertEqual(ctx["retest_g4_g5"]["within"], "12/12")
            # Not built = UNKNOWN, never PASS.
            self.assertIn("UNKNOWN", ctx["pairs_gate"])
            self.assertIn("UNKNOWN", ctx["g6_rule_gate"])

    def test_mae_unknown_floor_not_lowered(self):
        for ctx in self.out["harness"].values():
            mae = ctx["mae_holdout"]
            self.assertEqual(mae["status"], "UNKNOWN")
            self.assertEqual(mae["delta_bestimmbar"], 90)
            self.assertEqual(mae["delta_nonzero"], 48)
            self.assertEqual(mae["n_effective"], 90)
            self.assertLess(mae["mean_abs_delta_eff"], 1.0)
            self.assertEqual(
                mae["floors_unchanged"],
                {"min_mean_abs_delta_eff": 1.0, "min_n_c": 72, "min_nonzero": 36},
            )

    def test_deterministic_byte_identical(self):
        again = dry.run(B_TEST)
        self.assertEqual(
            json.dumps(self.out, sort_keys=True), json.dumps(again, sort_keys=True)
        )
        self.assertEqual(
            self.out["sampler"]["result_hash"], again["sampler"]["result_hash"]
        )


if __name__ == "__main__":
    unittest.main()
