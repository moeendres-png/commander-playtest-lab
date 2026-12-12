"""Synthetische Known-Answer-Tests für den B4-Harness (B4-Statistik §6).

Alle Daten synthetisch mit bekanntem Ergebnis. Kein Pilot, keine echten
Bewertungen. Ausführen: python3 -m unittest discover -v
"""

import hashlib
import inspect
import math
import unittest

import harness as h

HASH = "synthetic-contract-hash"
CTX = "TAM-6P"


def rows_from_d(d_values):
    """H=50, R=60, delta=d  =>  d_i = |H-R|-|G-R| = 10-(10-d) = d."""
    return [h.HoldoutRow(f"c{i}", 50.0, float(d), 60.0) for i, d in enumerate(d_values)]


class TestBasics(unittest.TestCase):
    def test_median_even_is_mean_of_middle(self):
        self.assertEqual(h.median([4, 1, 3, 2]), 2.5)

    def test_percentile_linear_type7(self):
        xs = list(range(1, 101))
        self.assertAlmostEqual(h.percentile(xs, 0.025), 3.475, places=12)
        self.assertAlmostEqual(h.percentile(xs, 0.975), 97.525, places=12)
        self.assertEqual(h.percentile([7], 0.025), 7.0)

    def test_seed_derivation_matches_spec_formula(self):
        material = b"\x00".join([HASH.encode(), CTX.encode(), b"mae-bootstrap-v1", b"10000"])
        expected = int.from_bytes(hashlib.sha256(material).digest()[:8], "little")
        self.assertEqual(h.derive_seed(HASH, CTX, "mae-bootstrap-v1", 10000), expected)

    def test_pcg64_raw_matches_numpy_reference(self):
        # Referenzwerte in der Entwicklung gegen NumPy 1.26 PCG64 roh geprüft
        # (gleicher State/Inc); hier als Regression-Pin, keine Dependency.
        rng = h.PCG64.from_state_inc(
            0x0123456789ABCDEFFEDCBA9876543210, 0x14057B7EF767814FDA3E39CB94B95BDB
        )
        got = [rng.next_u64() for _ in range(5)]
        self.assertEqual(
            got,
            [
                0x31C69E9A0AD2C97F,
                0x3D96499A0D5693A3,
                0x8385820366A8D471,
                0xDC232794BAE4B8D3,
                0xC1174F39A2A3AF4E,
            ],
        )

    def test_randbelow_range_and_determinism(self):
        a = h.PCG64(HASH, CTX, "x", 100)
        b = h.PCG64(HASH, CTX, "x", 100)
        seq_a = [a.randbelow(24) for _ in range(500)]
        self.assertEqual(seq_a, [b.randbelow(24) for _ in range(500)])
        self.assertTrue(all(0 <= v < 24 for v in seq_a))
        c = h.PCG64(HASH, "Chulane-6P", "x", 100)
        self.assertNotEqual(seq_a, [c.randbelow(24) for _ in range(500)])

    def test_bootstrap_default_B_is_10000(self):
        self.assertEqual(
            inspect.signature(h.mae_mehrwert).parameters["B"].default, 10_000
        )
        self.assertEqual(
            inspect.signature(h.cluster_bootstrap).parameters["B"].default, 10_000
        )

    def test_cluster_bootstrap_resamples_whole_clusters(self):
        clusters = [(1, 100), (2, 200), (3, 300)]
        seen = []

        def stat(sample):
            for cluster in sample:
                assert cluster in clusters  # Paar bleibt als Block zusammen
            seen.append(tuple(sample))
            return h.mean([c[0] for c in sample])

        boot = h.cluster_bootstrap(
            clusters, stat, contract_hash=HASH, context_id=CTX,
            analysis_id="cluster-test", B=200,
        )
        self.assertEqual(len(boot.reps), 200)
        self.assertEqual(boot.degenerate, 0)
        self.assertFalse(boot.primary)  # B != 10.000 = Sensitivität

    def test_bootstrap_reproducible_same_hash_differs_by_context(self):
        kw = dict(contract_hash=HASH, analysis_id="mae-bootstrap-v1", B=1000)
        stat = lambda s: h.mean(s)  # noqa: E731
        a = h.cluster_bootstrap([2, 0, -1, 3], stat, context_id=CTX, **kw)
        b = h.cluster_bootstrap([2, 0, -1, 3], stat, context_id=CTX, **kw)
        c = h.cluster_bootstrap([2, 0, -1, 3], stat, context_id="Chulane-6P", **kw)
        self.assertEqual(a.ci95(), b.ci95())
        self.assertNotEqual(a.reps, c.reps)


class TestICC(unittest.TestCase):
    def test_perfect_agreement_varied_cards_is_1(self):
        X = [[10, 10, 10], [30, 30, 30], [55, 55, 55], [80, 80, 80]]
        self.assertAlmostEqual(h.icc_2_1(X), 1.0, places=12)

    def test_constant_rater_offset_lowers_absolute_icc(self):
        # B = A+10, C = A: Konsistenz wäre 1, absolut exakt 5/6.
        X = [[10, 20, 10], [20, 30, 20], [30, 40, 30], [40, 50, 40]]
        self.assertAlmostEqual(h.icc_2_1(X), 5 / 6, places=12)

    def test_all_identical_is_undefined_not_1(self):
        self.assertIsNone(h.icc_2_1([[50, 50, 50]] * 4))

    def test_hand_computed_4x3(self):
        # ANOVA von Hand: MSR=514,75 MSC=1,75 MSE=1,75 -> ICC=684/691.
        X = [[10, 12, 11], [20, 22, 21], [30, 28, 29], [40, 42, 44]]
        self.assertAlmostEqual(h.icc_2_1(X), 684 / 691, places=12)
        vc = h.variance_components(X)
        self.assertAlmostEqual(vc["MSR"], 514.75, places=12)
        self.assertAlmostEqual(vc["MSE"], 1.75, places=12)

    def test_negative_icc_not_clamped(self):
        X = [[0, 100, 50], [100, 0, 50], [0, 100, 50], [100, 0, 50]]
        self.assertLess(h.icc_2_1(X), 0)

    def test_gate_pass_and_ci_reported(self):
        X = [[10 + 3 * i, 11 + 3 * i, 9 + 3 * i] for i in range(24)]
        res = h.icc_gate(X, contract_hash=HASH, context_id=CTX, B=500, planned_rows=24)
        self.assertEqual(res.status, h.Status.PASS)
        self.assertGreaterEqual(res.icc, 0.80)
        self.assertIsNotNone(res.ci95)
        self.assertEqual(res.n_complete, 24)
        self.assertFalse(res.primary_B)

    def test_missing_over_5_percent_is_hold(self):
        X = [[10 + 3 * i, 11 + 3 * i, 9 + 3 * i] for i in range(24)]
        X[0][0] = X[1][0] = None  # 2/24 = 8,3 % bei Rater 0
        res = h.icc_gate(X, contract_hash=HASH, context_id=CTX, B=200, planned_rows=24)
        self.assertEqual(res.status, h.Status.HOLD)
        self.assertEqual(res.excluded_rows, 2)
        self.assertEqual(res.n_complete, 22)

    def test_missing_within_5_percent_counts_excluded(self):
        X = [[10 + 3 * i, 11 + 3 * i, 9 + 3 * i] for i in range(24)]
        X[0][1] = None  # 1/72 gesamt, 1/24=4,2 % je Rater
        res = h.icc_gate(X, contract_hash=HASH, context_id=CTX, B=200, planned_rows=24)
        self.assertNotEqual(res.status, h.Status.HOLD)
        self.assertEqual(res.excluded_rows, 1)
        self.assertEqual(res.missing_cells, 1)

    def test_icc_rejects_missing_in_complete_matrix(self):
        with self.assertRaises(ValueError):
            h.icc_2_1([[1, None, 2], [3, 4, 5]])


class TestAgreementGates(unittest.TestCase):
    def test_pairwise_differences_72_for_24x3(self):
        X = [[10, 12, 11]] * 24
        diffs = h.pairwise_abs_differences(X)
        self.assertEqual(len(diffs), 72)
        self.assertEqual(h.agreement_gates(diffs, planned_denominator=72).median_diff, 1.0)

    def test_median_boundary_10_passes(self):
        self.assertEqual(h.agreement_gates([10.0] * 72, planned_denominator=72).median_status, h.Status.PASS)
        self.assertEqual(
            h.agreement_gates([10.0001] * 72, planned_denominator=72).median_status, h.Status.FAIL
        )

    def test_ge15_14_of_72_passes_15_fails(self):
        ok = h.agreement_gates([15.0] * 14 + [0.0] * 58, planned_denominator=72)
        bad = h.agreement_gates([15.0] * 15 + [0.0] * 57, planned_denominator=72)
        self.assertEqual((ok.ge15_count, ok.denominator), (14, 72))
        self.assertEqual(ok.ge15_status, h.Status.PASS)
        self.assertEqual(bad.ge15_status, h.Status.FAIL)  # 15/72 = 20,8 %

    def test_empty_diffs_unknown(self):
        self.assertEqual(h.agreement_gates([]).status, h.Status.UNKNOWN)

    def test_missing_shrinks_denominator_not_filled(self):
        diffs = h.pairwise_abs_differences([[10, None, 25], [10, 12, 11]])
        self.assertEqual(sorted(diffs), [1.0, 1.0, 2.0, 15.0])


class TestRetest(unittest.TestCase):
    def test_boundary_pass_10_of_12_median_5(self):
        entries = [(50, 55, 24)] * 10 + [(50, 80, 30)] * 2  # diffs 5x10, 30x2
        res = h.retest_gates(entries)
        self.assertEqual(res.status, h.Status.PASS)
        self.assertEqual(res.within_count, 10)
        self.assertEqual(res.median_abs_diff, 5.0)

    def test_9_of_12_fails(self):
        entries = [(50, 55, 24)] * 9 + [(50, 80, 30)] * 3
        self.assertEqual(h.retest_gates(entries).status, h.Status.FAIL)

    def test_median_over_5_fails_even_if_within(self):
        entries = [(50, 56, 24)] * 12  # alle <=10, Median 6
        res = h.retest_gates(entries)
        self.assertEqual(res.within_status, h.Status.PASS)
        self.assertEqual(res.median_status, h.Status.FAIL)
        self.assertEqual(res.status, h.Status.FAIL)

    def test_under_24h_and_missing_count_not_within(self):
        entries = [(50, 50, 23.9)] + [(50, None, 48)] + [(50, 52, 48)] * 10
        res = h.retest_gates(entries)
        self.assertEqual(res.valid, 10)
        self.assertEqual(res.invalid_or_missing, 2)
        self.assertEqual(res.planned, 12)
        self.assertEqual(res.status, h.Status.UNKNOWN)  # B1 v3 §8.2

    def test_no_valid_unknown(self):
        res = h.retest_gates([(50, None, None)] * 12)
        self.assertEqual(res.status, h.Status.UNKNOWN)
        self.assertIsNone(res.median_abs_diff)


class TestBlandAltmanAndRanks(unittest.TestCase):
    def test_bland_altman_known(self):
        ba = h.bland_altman([10, 20, 30], [12, 18, 33])  # diffs -2, 2, -3
        self.assertEqual(ba.n, 3)
        self.assertAlmostEqual(ba.bias, -1.0, places=12)
        self.assertAlmostEqual(ba.sd_diff, math.sqrt(7), places=12)
        self.assertAlmostEqual(ba.loa_lower, -1 - 1.96 * math.sqrt(7), places=12)
        self.assertAlmostEqual(ba.loa_upper, -1 + 1.96 * math.sqrt(7), places=12)

    def test_bland_altman_missing_pairs_excluded(self):
        ba = h.bland_altman([10, None, 30], [12, 18, None])
        self.assertEqual(ba.n, 1)
        self.assertIsNone(ba.sd_diff)
        self.assertIsNone(ba.loa_lower)

    def test_spearman_ties_known(self):
        # Gegen scipy spearmanr verifiziert: 0,9210526315789475
        self.assertAlmostEqual(
            h.spearman([1, 2, 2, 3, 4], [1, 2, 3, 3, 5]),
            0.9210526315789475, places=12,
        )

    def test_spearman_perfect_and_constant(self):
        self.assertAlmostEqual(h.spearman([1, 2, 3], [10, 20, 30]), 1.0, places=12)
        self.assertAlmostEqual(h.spearman([1, 2, 3], [30, 20, 10]), -1.0, places=12)
        self.assertIsNone(h.spearman([5, 5, 5], [1, 2, 3]))

    def test_kendall_tau_b_ties_known(self):
        # Gegen scipy kendalltau variant='b' verifiziert: 8/9
        res = h.kendall_tau_b([1, 2, 2, 3, 4], [1, 2, 3, 3, 5])
        self.assertAlmostEqual(res.tau_b, 8 / 9, places=12)
        self.assertEqual(res.ties_x_only + res.ties_y_only, 2)

    def test_kendall_perfect_reverse_and_all_tied(self):
        self.assertAlmostEqual(h.kendall_tau_b([1, 2, 3], [1, 2, 3]).tau_b, 1.0, places=12)
        self.assertAlmostEqual(h.kendall_tau_b([1, 2, 3], [3, 2, 1]).tau_b, -1.0, places=12)
        self.assertIsNone(h.kendall_tau_b([5, 5], [5, 5]).tau_b)


class TestMAE(unittest.TestCase):
    def mae(self, rows, **kw):
        kw.setdefault("B", 2000)
        # Synthetische Klein-n-Faelle: Floors explizit nicht-primaer.
        kw.setdefault("min_n_c", 0)
        kw.setdefault("min_nonzero", 0)
        kw.setdefault("min_mean_abs_delta_eff", 0.0)
        return h.mae_mehrwert(rows, contract_hash=HASH, context_id=CTX, **kw)

    def test_spec_case_d_mean_exactly_1(self):
        res = self.mae(rows_from_d([2, 0, -1, 3]))
        self.assertAlmostEqual(res.mehrwert, 1.0, places=12)
        self.assertLess(res.lower95, 1.0)
        self.assertEqual(res.status, h.Status.FAIL)  # L <= 0 bei dieser Streuung

    def test_all_zero_delta_fails_lower_not_above_0(self):
        res = self.mae(rows_from_d([0, 0, 0, 0]))
        self.assertEqual(res.mehrwert, 0.0)
        self.assertEqual(res.ci95, (0.0, 0.0))
        self.assertEqual(res.status, h.Status.FAIL)

    def test_all_d_2_passes_degenerate_ci(self):
        res = self.mae(rows_from_d([2, 2, 2, 2]))
        self.assertEqual(res.ci95, (2.0, 2.0))
        self.assertEqual(res.status, h.Status.PASS)

    def test_below_1_but_positive_lower_fails(self):
        res = self.mae(rows_from_d([0.5] * 10))  # "nicht schlechter" != Mehrwert
        self.assertGreater(res.lower95, 0)
        self.assertEqual(res.status, h.Status.FAIL)

    def test_unknown_delta_halves_n_no_zero_insertion(self):
        rows = rows_from_d([2, 2]) + [
            h.HoldoutRow("u1", 50.0, None, 60.0),
            h.HoldoutRow("u2", 50.0, None, 60.0),
        ]
        res = self.mae(rows)
        self.assertEqual((res.delta_bestimmbar, res.n_total), (2, 4))
        self.assertEqual(res.n_effective, 2)
        self.assertAlmostEqual(res.mehrwert, 2.0, places=12)
        # Verdünnt (unbekannt als 0) getrennt gekennzeichnet: (2+2+0+0)/4
        self.assertAlmostEqual(res.mehrwert_diluted_unknown_as_0, 1.0, places=12)
        self.assertEqual(res.n_diluted, 4)

    def test_clip_at_100_delta_eff(self):
        # delta=4 = Kappe (Default); G=clip(99+4)=100
        rows = [h.HoldoutRow("a", 99.0, 4.0, 100.0), h.HoldoutRow("b", 99.0, 4.0, 100.0)]
        res = self.mae(rows)
        self.assertAlmostEqual(res.mehrwert, 1.0, places=12)  # G=100, d=1-0
        self.assertAlmostEqual(res.mean_abs_delta_eff, 1.0, places=12)
        self.assertEqual(res.clip_count, 2)

    def test_n0_and_n1_unknown(self):
        self.assertEqual(self.mae([h.HoldoutRow("a", 50.0, None, 60.0)]).status,
                         h.Status.UNKNOWN)
        res1 = self.mae(rows_from_d([3]))
        self.assertEqual(res1.status, h.Status.UNKNOWN)
        self.assertAlmostEqual(res1.mehrwert, 3.0, places=12)  # nur deskriptiv

    def test_incomplete_holdout_unknown(self):
        res = self.mae(rows_from_d([2, 2, 2]), holdout_complete=False)
        self.assertEqual(res.status, h.Status.UNKNOWN)

    def test_counters_and_diagnostics(self):
        rows = rows_from_d([2, 0, -1, 3]) + [h.HoldoutRow("x", 50.0, None, None)]
        res = self.mae(rows)
        self.assertEqual(res.delta_nonzero, 3)
        self.assertEqual(res.excluded["delta_unbekannt"], 1)
        self.assertEqual(res.excluded["R_fehlt"], 1)
        self.assertEqual(res.d_sign_counts, {"pos": 2, "null": 1, "neg": 1})
        self.assertAlmostEqual(res.p_nonzero_in_primary, 0.75, places=12)
        self.assertAlmostEqual(res.mehrwert_delta_nonzero_only, 4 / 3, places=12)
        self.assertIsNotNone(res.leave_one_out_range)
        self.assertAlmostEqual(res.max_leverage, 3 / 6, places=12)

    def test_reproducible_ci_same_seed(self):
        rows = rows_from_d([2, 0, -1, 3, 1, 2, 0, 1])
        self.assertEqual(self.mae(rows).ci95, self.mae(rows).ci95)

    def test_out_of_range_H_rejected(self):
        with self.assertRaises(ValueError):
            self.mae([h.HoldoutRow("a", 101.0, 1.0, 60.0)])


class TestBH(unittest.TestCase):
    def test_known_adjustment(self):
        res = h.benjamini_hochberg([0.01, 0.04, 0.03, 0.005], q=0.05)
        self.assertEqual([round(e.p_adjusted, 12) for e in res.entries],
                         [0.02, 0.04, 0.04, 0.02])
        self.assertEqual(res.n_reject, 4)
        self.assertEqual([e.p for e in res.entries], [0.01, 0.04, 0.03, 0.005])

    def test_no_rejection_and_monotonicity(self):
        res = h.benjamini_hochberg([0.5, 0.6, 0.9])
        self.assertEqual(res.n_reject, 0)
        adj_sorted = [e.p_adjusted for e in sorted(res.entries, key=lambda e: e.p)]
        self.assertEqual(adj_sorted, sorted(adj_sorted))

    def test_default_q_is_005(self):
        self.assertEqual(inspect.signature(h.benjamini_hochberg).parameters["q"].default, 0.05)

    def test_invalid_p_fail_closed(self):
        for bad in ([0.01, 1.2], [0.01, None], [float("nan")]):
            with self.assertRaises(ValueError):
                h.benjamini_hochberg(bad)


# Synthetischer Stand-in für die eine reine B2-Δ-Funktion (NICHT Produktion):
# Δ = clip(-cap, cap, Σ Kanalterme), U-Term prior-geschrumpft, LOSO über
# source/lineage der Kanalterme. Der Harness selbst rechnet Δ nie.
def synthetic_delta(row, config):
    cap = config.get("cap", 4.0)
    kappa = config.get("prior_kappa", 50.0)
    total = 0.0
    any_term = False
    for term in row["terms"]:
        if config.get("exclude_source") == term["source"]:
            continue
        if config.get("exclude_lineage") == term["lineage"]:
            continue
        value = term["value"]
        if term["channel"] == "U":
            value = value * 100.0 / (100.0 + kappa)
        total += term["weight"] * value
        any_term = True
    if not any_term:
        return None
    return h.clip(-cap, cap, total)


def sensitivity_rows():
    rows = []
    for i in range(8):
        rows.append({
            "H": 50.0, "R": 60.0,
            "terms": [
                {"source": "src-a", "lineage": "lin-1", "channel": "U",
                 "weight": 1.5, "value": 1.0},
                {"source": "src-b", "lineage": "lin-2", "channel": "P",
                 "weight": 2.0, "value": 0.5},
            ],
        })
    return rows


BASELINE = h.SensitivityVariant(
    "baseline", "baseline", {"cap": 4.0, "prior_kappa": 50.0}
)


class TestSensitivity(unittest.TestCase):
    def run_sens(self, variants, rows=None, stored=True):
        rows = sensitivity_rows() if rows is None else rows
        return h.run_sensitivity(
            rows, variants, synthetic_delta,
            stored_delta=(lambda r: synthetic_delta(r, dict(BASELINE.config)))
            if stored else None,
        )

    def test_kappe_prior_loso_grid_complete(self):
        variants = (
            [BASELINE] + h.kappe_variants() + h.prior_variants()
            + h.loso_variants(["src-a", "src-b"], ["lin-1", "lin-2"])
        )
        res = self.run_sens(variants)
        self.assertEqual(res.status, "COMPLETE")
        self.assertEqual(res.baseline_equivalence, "EXACT")
        by_name = {r.name: r for r in res.rows}
        # Baseline Δ = 1,5*(100/150)+2*0,5 = 2,0 -> Mehrwert 2,0
        self.assertAlmostEqual(by_name["baseline"].mehrwert, 2.0, places=12)
        self.assertAlmostEqual(by_name["kappe-0"].mehrwert, 0.0, places=12)
        self.assertAlmostEqual(by_name["kappe-4.5"].mehrwert, 2.0, places=12)
        # Prior 100 schrumpft U stärker als Prior 25
        self.assertLess(by_name["prior-100"].mehrwert, by_name["prior-25"].mehrwert)
        # LOSO src-a entfernt U-Term: Δ=1,0; src-b entfernt P: Δ=1,0
        self.assertAlmostEqual(by_name["loso-source-src-a"].mehrwert, 1.0, places=12)
        self.assertAlmostEqual(by_name["loso-lineage-lin-2"].mehrwert, 1.0, places=12)

    def test_baseline_mismatch_is_failed(self):
        rows = sensitivity_rows()
        res = h.run_sensitivity(
            rows, [BASELINE], synthetic_delta,
            stored_delta=lambda r: 0.0,  # zweite Implementierung simuliert
        )
        self.assertEqual(res.baseline_equivalence, "MISMATCH")
        self.assertEqual(res.status, "FAILED")

    def test_invalid_variant_failed_not_removed(self):
        def flaky(row, config):
            if config.get("cap") == 2.0:
                raise RuntimeError("synthetischer Fehler")
            return synthetic_delta(row, config)

        res = h.run_sensitivity(
            sensitivity_rows(), [BASELINE] + h.kappe_variants(), flaky
        )
        self.assertEqual(res.status, "FAILED")
        failed = [r for r in res.rows if r.status == "FAILED"]
        self.assertEqual([r.name for r in failed], ["kappe-2"])
        self.assertIn("synthetischer Fehler", failed[0].reason)
        self.assertEqual(len(res.rows), 5)  # berichtet, nicht entfernt

    def test_population_change_flagged(self):
        rows = sensitivity_rows()
        rows[0]["terms"] = [rows[0]["terms"][0]]  # nur src-a
        res = self.run_sens([BASELINE] + h.loso_variants(["src-a"], []), rows=rows)
        loso = res.rows[1]
        self.assertTrue(loso.population_changed_vs_baseline)
        self.assertEqual(loso.n_effective, 7)

    def test_sign_flip_from_zero_baseline_and_duplicate_names(self):
        rows = [{"H": 50.0, "R": 60.0}]
        fn = lambda r, c: c.get("d", 0.0)  # noqa: E731
        res = h.run_sensitivity(
            rows,
            [h.SensitivityVariant("baseline", "baseline", {"d": 0.0}),
             h.SensitivityVariant("v", "kappe", {"d": -1.0})],
            fn,
        )
        self.assertTrue(res.rows[1].sign_flip_vs_baseline)
        with self.assertRaises(ValueError):
            h.run_sensitivity(
                rows,
                [h.SensitivityVariant("baseline", "baseline", {}),
                 h.SensitivityVariant("baseline", "kappe", {})],
                fn,
            )

    def test_exactly_one_baseline_required(self):
        with self.assertRaises(ValueError):
            h.run_sensitivity(sensitivity_rows(), h.kappe_variants(), synthetic_delta)


def triaden_refs(n=16):
    return [[f"t{i}a", f"t{i}b", f"t{i}c"] for i in range(n)]


class TestTriaden(unittest.TestCase):
    def gate(self, refs, ans, **kw):
        kw.setdefault("rater_id", "rater-1")
        kw.setdefault("context_id", CTX)
        return h.triaden_gate(refs, ans, **kw)

    def test_44_of_48_passes(self):
        refs = triaden_refs()
        ans = [list(r) for r in refs]
        # 2 Triaden je ein Tausch: je 1 korrekt statt 3 -> 48-4=44
        ans[0] = [refs[0][1], refs[0][0], refs[0][2]]
        ans[1] = [refs[1][1], refs[1][0], refs[1][2]]
        res = self.gate(refs, ans)
        self.assertEqual((res.correct, res.planned, res.required), (44, 48, 44))
        self.assertEqual(res.status, h.Status.PASS)
        self.assertEqual(res.exact_triads, 14)
        self.assertEqual((res.rater_id, res.context_id), ("rater-1", CTX))

    def test_43_of_48_fails_missing_not_correct(self):
        refs = triaden_refs()
        ans = [list(r) for r in refs]
        ans[0] = [refs[0][1], refs[0][0], refs[0][2]]
        ans[1] = [refs[1][1], refs[1][0], refs[1][2]]
        ans[2] = [refs[2][0], refs[2][1], None]  # fehlend = nicht korrekt
        res = self.gate(refs, ans)
        self.assertEqual(res.correct, 43)
        self.assertEqual(res.missing, 1)
        self.assertEqual(res.status, h.Status.FAIL)

    def test_planned_denominator_missing_triads_not_correct(self):
        refs = triaden_refs(14)  # nur 14/16 geliefert, alle korrekt = 42/48
        res = self.gate(refs, [list(r) for r in refs])
        self.assertEqual((res.correct, res.planned, res.missing), (42, 48, 6))
        self.assertEqual(res.status, h.Status.FAIL)
        # Je Rater+Kontext getrennt: anderer Rater, voll korrekt
        refs16 = triaden_refs()
        other = self.gate(refs16, [list(r) for r in refs16],
                          rater_id="rater-2", context_id="Chulane-6P")
        self.assertEqual((other.correct, other.status), (48, h.Status.PASS))

    def test_preflight_planned_12_required_11_and_excess_hold(self):
        refs = triaden_refs(4)
        res = self.gate(refs, [list(r) for r in refs], planned=12)
        self.assertEqual((res.required, res.status), (11, h.Status.PASS))
        refs17 = triaden_refs(17)
        excess = self.gate(refs17, [list(r) for r in refs17])
        self.assertEqual(excess.status, h.Status.HOLD)

    def test_duplicate_card_across_triads_fail_closed(self):
        refs = triaden_refs()
        refs[1][0] = refs[0][0]
        with self.assertRaises(ValueError):
            self.gate(refs, [list(r) for r in refs])

    def test_order_length_not_3_no_correct_credit_foreign_card(self):
        refs = triaden_refs()
        ans = [list(r) for r in refs]
        # Fremdkarte als 4. Element: alle 3 Positionen "korrekt", aber
        # Länge 4 => kein Korrekt-Kredit für diese Triade (45 statt 48).
        ans[0] = list(refs[0]) + ["fremdkarte"]
        res = self.gate(refs, ans)
        self.assertEqual((res.correct, res.incorrect, res.exact_triads), (45, 3, 15))
        self.assertIn("Länge != 3", res.reason)
        # Verkürzte Ordnung Länge 2: ebenfalls 0 statt 2 Teil-Kredit.
        ans[1] = list(refs[1][:2])
        res2 = self.gate(refs, ans)
        self.assertEqual((res2.correct, res2.incorrect), (42, 6))
        self.assertEqual(res2.status, h.Status.FAIL)  # 42 < 44


class TestRetestRequiredAndInvalid(unittest.TestCase):
    def test_required_ceil_planned_times_10_over_12(self):
        res = h.retest_gates([(50, 52, 48)] * 12)
        self.assertEqual(res.required_within, 10)
        self.assertEqual(res.required, 10)
        # Abweichung vom Default 12 nur explizit deklariert:
        res6 = h.retest_gates([(50, 52, 48)] * 6, planned=6)  # ceil(6*10/12)=5
        self.assertEqual((res6.required_within, res6.status), (5, h.Status.PASS))
        res7 = h.retest_gates([(50, 52, 48)] * 5, planned=7)  # ceil(70/12)=6
        self.assertEqual(res7.required_within, 6)
        self.assertEqual(res7.invalid_or_missing, 2)
        self.assertEqual(res7.status, h.Status.UNKNOWN)  # B1 v3 §8.2

    def test_default_planned_12_not_len_entries(self):
        # 19 Einträge ohne planned: Nenner bleibt 12 (nicht 19),
        # Überschuss = HOLD statt PASS auf aufgeblähtem Nenner.
        res = h.retest_gates([(50, 52, 48)] * 19)
        self.assertEqual((res.planned, res.required_within), (12, 10))
        self.assertEqual(res.status, h.Status.HOLD)
        self.assertEqual(
            inspect.signature(h.retest_gates).parameters["planned"].default, 12
        )
        # Weniger Einträge ohne planned schrumpft den Nenner nicht:
        res6 = h.retest_gates([(50, 52, 48)] * 6)
        self.assertEqual((res6.planned, res6.required_within, res6.invalid_or_missing),
                         (12, 10, 6))
        self.assertEqual(res6.status, h.Status.UNKNOWN)  # B1 v3 §8.2

    def test_planned_0_unknown_consistent(self):
        res = h.retest_gates([], planned=0)
        self.assertEqual(res.status, h.Status.UNKNOWN)
        self.assertEqual(res.median_status, h.Status.UNKNOWN)
        self.assertEqual(res.within_status, h.Status.UNKNOWN)
        self.assertEqual(res.required_within, 0)

    def test_nan_inf_bool_count_invalid_not_crash(self):
        entries = ([(50, 52, 48)] * 10
                   + [(50, float("nan"), 48), (float("inf"), 52, 48)])
        res = h.retest_gates(entries)
        self.assertEqual((res.valid, res.invalid_or_missing), (10, 2))
        self.assertEqual(res.status, h.Status.UNKNOWN)  # B1 v3 §8.2
        res_bool = h.retest_gates([(50, True, 48)] * 12)
        self.assertEqual(res_bool.valid, 0)
        self.assertEqual(res_bool.status, h.Status.UNKNOWN)


class TestPlannedDenominators(unittest.TestCase):
    def matrix24(self):
        return [[10 + 3 * i, 11 + 3 * i, 9 + 3 * i] for i in range(24)]

    def test_icc_empty_unknown_not_valueerror(self):
        res = h.icc_gate([], contract_hash=HASH, context_id=CTX, B=100)
        self.assertEqual(res.status, h.Status.UNKNOWN)
        self.assertIsNone(res.icc)
        self.assertEqual((res.n_rows, res.planned_rows, res.planned_k), (0, 120, 3))  # B1 v3 Default

    def test_icc_planned_rows_deviation_hold(self):
        res = h.icc_gate(self.matrix24()[:23], contract_hash=HASH,
                         context_id=CTX, B=100, planned_rows=24)
        self.assertEqual(res.status, h.Status.HOLD)
        self.assertEqual((res.n_rows, res.planned_rows), (23, 24))
        self.assertIsNotNone(res.icc)  # nur deskriptiv
        # Explizit deklarierter kleinerer Nenner ist auswertbar
        ok = h.icc_gate(self.matrix24()[:23], contract_hash=HASH,
                        context_id=CTX, B=100, planned_rows=23, k=3)
        self.assertNotEqual(ok.status, h.Status.HOLD)

    def test_icc_planned_k_deviation_hold(self):
        X = [[10 + 3 * i, 11 + 3 * i] for i in range(24)]
        res = h.icc_gate(X, contract_hash=HASH, context_id=CTX, B=100)
        self.assertEqual(res.status, h.Status.HOLD)
        self.assertEqual((res.k, res.planned_k), (2, 3))

    def test_agreement_planned_denominator_enforced(self):
        self.assertEqual(h.agreement_gates([1.0] * 73, planned_denominator=72).status, h.Status.HOLD)
        # Schrumpfung ohne dokumentierten Missing-Anteil = HOLD
        self.assertEqual(h.agreement_gates([1.0] * 70, planned_denominator=72).status, h.Status.HOLD)
        # Dokumentiert <=5 % fehlend: auf tatsächlichem Nenner auswertbar
        ok = h.agreement_gates([1.0] * 70, planned_denominator=72, missing_share=1 / 72)
        self.assertEqual((ok.status, ok.denominator, ok.planned_denominator),
                         (h.Status.PASS, 70, 72))
        self.assertEqual(
            h.agreement_gates([1.0] * 70, planned_denominator=72, missing_share=0.10).status,
            h.Status.HOLD)
        self.assertEqual(
            h.agreement_gates([1.0] * 72, planned_denominator=72, missing_hold=True).status,
            h.Status.HOLD)
        self.assertEqual(
            h.agreement_gates([], planned_denominator=0).status,
            h.Status.UNKNOWN)

    def test_agreement_missing_share_checked_against_shrinkage(self):
        # Kleiner deklarierter Missing-Anteil deckt keine grosse
        # Schrumpfung: 36/72 Differenzen bei 1 % fehlend = HOLD.
        self.assertEqual(
            h.agreement_gates([1.0] * 36, planned_denominator=72, missing_share=0.01).status,
            h.Status.HOLD)
        # Schrumpfung ohne fehlende Urteile ist inkonsistent:
        self.assertEqual(
            h.agreement_gates([1.0] * 70, planned_denominator=72, missing_share=0.0).status,
            h.Status.HOLD)
        # Fehlende Urteile ohne Schrumpfung ebenfalls:
        self.assertEqual(
            h.agreement_gates([1.0] * 72, planned_denominator=72, missing_share=0.04).status,
            h.Status.HOLD)
        # Konsistenter Grenzfall bleibt auswertbar: 1 fehlendes Urteil
        # von 72 entfernt genau 2 von 72 Differenzen (Faktor 2).
        ok = h.agreement_gates([1.0] * 70, planned_denominator=72, missing_share=1 / 72)
        self.assertEqual(ok.status, h.Status.PASS)

    def test_agreement_from_matrix_missing_hold_coupling(self):
        X = self.matrix24()
        ok = h.agreement_gates_from_matrix(X, planned_rows=24)
        self.assertEqual((ok.status, ok.denominator), (h.Status.PASS, 72))
        X1 = [list(r) for r in X]
        X1[0][1] = None  # 1/72 fehlend, Nenner 70, kein HOLD
        shrunk = h.agreement_gates_from_matrix(X1, planned_rows=24)
        self.assertEqual((shrunk.status, shrunk.denominator), (h.Status.PASS, 70))
        X2 = [list(r) for r in X]
        X2[0][0] = X2[1][0] = None  # 2/24 Rater 0 > 5 % = HOLD
        held = h.agreement_gates_from_matrix(X2, planned_rows=24)
        self.assertEqual(held.status, h.Status.HOLD)
        self.assertTrue(held.missing_hold)
        dim = h.agreement_gates_from_matrix(X[:23], planned_rows=24)
        self.assertEqual(dim.status, h.Status.HOLD)


class TestDuplicateIDsAndB(unittest.TestCase):
    def test_cluster_bootstrap_duplicate_id_rejected(self):
        with self.assertRaises(ValueError):
            h.cluster_bootstrap(
                [1.0, 2.0], lambda s: h.mean(s), contract_hash=HASH,
                context_id=CTX, analysis_id="x", B=10,
                cluster_ids=["oracle-1", "oracle-1"])

    def test_mae_duplicate_card_id_rejected(self):
        rows = [h.HoldoutRow("dup", 50.0, 2.0, 60.0),
                h.HoldoutRow("dup", 50.0, 2.0, 60.0)]
        with self.assertRaises(ValueError):
            h.mae_mehrwert(rows, contract_hash=HASH, context_id=CTX, B=100)

    def test_icc_duplicate_row_id_rejected(self):
        X = [[10 + 3 * i, 11 + 3 * i, 9 + 3 * i] for i in range(24)]
        with self.assertRaises(ValueError):
            h.icc_gate(X, contract_hash=HASH, context_id=CTX, B=100,
                       row_ids=["dup"] * 24)

    def test_B_true_rejected_everywhere(self):
        with self.assertRaises(ValueError):
            h.cluster_bootstrap([1.0], lambda s: 1.0, contract_hash=HASH,
                                context_id=CTX, analysis_id="x", B=True)
        with self.assertRaises(ValueError):
            h.icc_gate([], contract_hash=HASH, context_id=CTX, B=True)
        with self.assertRaises(ValueError):
            h.mae_mehrwert(rows_from_d([2, 2]), contract_hash=HASH,
                           context_id=CTX, B=True)


class TestDeltaCap(unittest.TestCase):
    def test_mae_delta_over_cap_rejected_boundary_ok(self):
        with self.assertRaises(ValueError):
            h.mae_mehrwert([h.HoldoutRow("a", 50.0, 4.0001, 60.0)],
                           contract_hash=HASH, context_id=CTX, B=100)
        ok = h.mae_mehrwert(rows_from_d([4, 4]), contract_hash=HASH,
                            context_id=CTX, B=100, min_n_c=0, min_nonzero=0,
                            min_mean_abs_delta_eff=0.0)
        self.assertEqual(ok.status, h.Status.PASS)
        # Deklarierte größere Kappe erlaubt größeres Delta
        wide = h.mae_mehrwert([h.HoldoutRow("a", 50.0, 8.0, 60.0),
                               h.HoldoutRow("b", 50.0, 8.0, 60.0)],
                              contract_hash=HASH, context_id=CTX, B=100, cap=8.0,
                              min_n_c=0, min_nonzero=0, min_mean_abs_delta_eff=0.0)
        self.assertAlmostEqual(wide.mehrwert, 8.0, places=12)

    def test_sensitivity_delta_over_config_cap_failed(self):
        rows = [{"H": 50.0, "R": 60.0}]
        res = h.run_sensitivity(
            rows,
            [h.SensitivityVariant("baseline", "baseline", {"cap": 4.0}),
             h.SensitivityVariant("v", "kappe", {"cap": 2.0})],
            lambda r, c: 3.0,  # > Kappe 2 der Variante
        )
        self.assertEqual(res.status, "FAILED")
        self.assertEqual(res.rows[1].status, "FAILED")
        self.assertIn("cap", res.rows[1].reason)

    def test_sensitivity_cap_bound_to_primary_config(self):
        # Prior-Variante ohne eigene cap: Prüfung gegen die engere
        # Primär-Kappe 2 (baseline_config), nicht gegen Default 4.
        rows = [{"H": 50.0, "R": 60.0}]
        res = h.run_sensitivity(
            rows,
            [h.SensitivityVariant("baseline", "baseline", {"cap": 2.0}),
             h.SensitivityVariant("prior-25", "prior", {"prior_kappa": 25.0})],
            lambda r, c: 1.0 if "cap" in c else 3.0,  # 3 > Primär-Kappe 2
            baseline_config={"cap": 2.0},
        )
        self.assertEqual(res.rows[0].status, "OK")
        self.assertEqual(res.rows[1].status, "FAILED")
        self.assertIn("cap", res.rows[1].reason)
        self.assertEqual(res.status, "FAILED")


class TestSensitivityBaselineN0AndPopulation(unittest.TestCase):
    def test_baseline_n0_unknown_not_complete(self):
        rows = [{"H": 50.0, "R": 60.0}, {"H": 50.0, "R": 60.0}]
        res = h.run_sensitivity(
            rows, [BASELINE] + h.kappe_variants(),
            lambda r, c: None)  # Delta nirgends bestimmbar
        self.assertEqual(res.status, "UNKNOWN")
        self.assertEqual(res.rows[0].status, "UNKNOWN")
        self.assertEqual(res.rows[0].n_effective, 0)
        self.assertIsNone(res.rows[0].mehrwert)

    def test_population_changed_by_ids_same_n(self):
        rows = [{"card_id": cid, "H": 50.0, "R": 60.0}
                for cid in ("a", "b", "c")]

        def fn(row, config):
            active = config.get("active", ("a", "b"))
            return 1.0 if row["card_id"] in active else None

        res = h.run_sensitivity(
            rows,
            [h.SensitivityVariant("baseline", "baseline", {}),
             h.SensitivityVariant("v", "loso_source",
                                  {"active": ("b", "c")})],
            fn,
        )
        self.assertEqual(res.rows[0].n_effective, res.rows[1].n_effective)
        self.assertTrue(res.rows[1].population_changed_vs_baseline)
        self.assertFalse(res.rows[0].population_changed_vs_baseline)

    def test_sensitivity_duplicate_ids_fail_closed(self):
        rows = [{"card_id": "dup", "H": 50.0, "R": 60.0}] * 2
        with self.assertRaises(ValueError):
            h.run_sensitivity(rows, [BASELINE], lambda r, c: 1.0)


if __name__ == "__main__":
    unittest.main()


class TestReviewFixes20261212(unittest.TestCase):
    def test_defaults_are_b1_v3(self):
        self.assertEqual(h.ICC_PLANNED_ROWS, 120)
        self.assertEqual(h.AGREEMENT_PLANNED_DENOMINATOR, 360)
        self.assertEqual(inspect.signature(h.mae_mehrwert).parameters["min_n_c"].default, 72)
        self.assertEqual(inspect.signature(h.mae_mehrwert).parameters["min_nonzero"].default, 36)

    def test_mae_floors_unknown_not_pass(self):
        rows = rows_from_d([2.0] * 40)  # n_c=40 < 72
        res = h.mae_mehrwert(rows, contract_hash=HASH, context_id=CTX, B=100)
        self.assertEqual(res.status, h.Status.UNKNOWN)
        self.assertIn("nicht entscheidungsfaehig", res.reason)

    def test_g7_completeness(self):
        self.assertEqual(h.g7_completeness_gate([True] * 44 + [False] * 4).status, h.Status.PASS)
        self.assertEqual(h.g7_completeness_gate([True] * 43 + [False] * 5).status, h.Status.FAIL)
        self.assertEqual(h.g7_completeness_gate([True] * 49).status, h.Status.HOLD)
