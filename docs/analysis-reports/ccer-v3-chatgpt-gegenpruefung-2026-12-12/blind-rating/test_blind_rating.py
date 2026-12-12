#!/usr/bin/env python3
"""Positiv- + Negativtests (synthetisch). Kein Lead-Wert wird gelesen;
compare_lead wird nur als reine Funktion an synthetischen Zeilen und
als Sperr-Check (Attestierung fehlt) geprueft -- kein echter Vergleich."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blind_rating_validator as v  # noqa: E402
import compare_lead as cmp  # noqa: E402
import harness_check as hc  # noqa: E402

EXP = {"TAM": 2, "CHULANE": 2}


def base_rows():
    return [hc.synthetic_row("TAM", 0), hc.synthetic_row("TAM", 1),
            hc.synthetic_row("CHULANE", 0), hc.synthetic_row("CHULANE", 1)]


def universe_of(rows):
    return [{"commander": r["commander"], "oracle_id": r["oracle_id"],
             "card_name": r["card_name"]} for r in rows]


class TestValidatorPositive(unittest.TestCase):
    def test_valid_mini_universe_exact(self):
        rows = base_rows()
        res = v.validate_rows(rows, universe_of(rows), expected=EXP)
        self.assertTrue(res["valid"], res["errors"])
        self.assertEqual(res["identity_status"], "EXACT")
        self.assertEqual(res["bracket_cells_expected"], 12)
        # BR5 ist UNKNOWN (FRAME_NOT_BUILT), nie 0, Zelle getrennt
        self.assertEqual(res["cells"]["TAM|BR5"]["unknown"], 2)
        self.assertIsNone(res["cells"]["TAM|BR5"]["mean_h_rated_only"])
        self.assertTrue(res["cells"]["TAM|BR5"]["hold_over_5pct_missing"])

    def test_no_universe_identity_unknown(self):
        res = v.validate_rows(base_rows(), expected=EXP)
        self.assertTrue(res["valid"], res["errors"])
        self.assertEqual(res["identity_status"], "UNKNOWN_NO_UNIVERSE")

    def test_real_expected_counts(self):
        self.assertEqual(v.EXPECTED, {"TAM": 1649, "CHULANE": 6329})
        self.assertEqual(v.EXPECTED_TOTAL, 7978)
        self.assertEqual(1649 + 6329, 7978)

    def test_h_formula_known_answers(self):
        self.assertEqual(v.compute_h(100, 100, 40, 100), 100.0)   # Clip oben
        self.assertEqual(v.compute_h(0, 0, -40, 0), 0.0)          # Clip unten
        self.assertAlmostEqual(v.compute_h(50, 50, 0, 50), 50.0)
        self.assertAlmostEqual(v.compute_h(80, 40, 20, 60), 70.0)

    def test_harness_check_synthetic(self):
        res = hc.run()
        self.assertTrue(res["synthetic_validator_valid"], res)
        self.assertEqual(res["b4_icc_perfect_agreement"], 1.0)


class TestValidatorNegative(unittest.TestCase):
    def assert_invalid(self, rows, needle, universe=None):
        res = v.validate_rows(rows, universe, expected=EXP)
        self.assertFalse(res["valid"])
        self.assertTrue(any(needle in e for e in res["errors"]),
                        f"{needle!r} nicht in {res['errors']}")

    def mutated(self, fn):
        rows = copy.deepcopy(base_rows())
        fn(rows)
        return rows

    def test_neg_missing_item_count(self):
        self.assert_invalid(base_rows()[:3], "Vollstaendigkeit")

    def test_neg_extra_item_count(self):
        rows = base_rows() + [hc.synthetic_row("TAM", 9)]
        self.assert_invalid(rows, "Vollstaendigkeit TAM: 3 != 2")

    def test_neg_duplicate_oracle_id(self):
        rows = self.mutated(lambda r: r[1].update(oracle_id=r[0]["oracle_id"]))
        self.assert_invalid(rows, "Duplikat (commander, oracle_id)")

    def test_neg_duplicate_card_name(self):
        rows = self.mutated(lambda r: r[1].update(card_name=r[0]["card_name"]))
        self.assert_invalid(rows, "Duplikat Kartenname")

    def test_neg_br2_cell(self):
        def f(r):
            r[0]["brackets"]["BR2"] = dict(r[0]["brackets"]["BR3"])
        self.assert_invalid(self.mutated(f), "BR1/BR2 verboten")

    def test_neg_missing_br5_cell(self):
        self.assert_invalid(
            self.mutated(lambda r: r[0]["brackets"].pop("BR5")),
            "keine Zelle")

    def test_neg_unknown_with_zero_score(self):
        # Kern-UNKNOWN-Regel: UNKNOWN mit h=0 ist verboten, nicht "0 Punkte"
        def f(r):
            r[0]["brackets"]["BR5"]["h"] = 0
        self.assert_invalid(self.mutated(f), "UNKNOWN ist null, nie 0")

    def test_neg_unknown_without_reason(self):
        def f(r):
            r[0]["brackets"]["BR5"]["reason_code"] = None
        self.assert_invalid(self.mutated(f), "reason_code")

    def test_neg_rated_with_null_component(self):
        def f(r):
            r[0]["brackets"]["BR3"]["k3"] = None
        self.assert_invalid(self.mutated(f), "keine Imputation")

    def test_neg_k3_out_of_range(self):
        def f(r):
            r[0]["brackets"]["BR3"]["k3"] = 41
        self.assert_invalid(self.mutated(f), "ausserhalb [-40,40]")

    def test_neg_h_not_recomputed(self):
        def f(r):
            r[0]["brackets"]["BR3"]["h"] = 99
        self.assert_invalid(self.mutated(f), "nachgerechnet")

    def test_neg_holistic_not_integer(self):
        def f(r):
            r[0]["brackets"]["BR3"]["holistic"] = 50.5
        self.assert_invalid(self.mutated(f), "nicht ganzzahlig")

    def test_neg_bool_is_not_number(self):
        def f(r):
            r[0]["brackets"]["BR3"]["k1"] = True
        self.assert_invalid(self.mutated(f), "RATED aber k1=True")

    def test_neg_forbidden_usage_field(self):
        def f(r):
            r[0]["usage_rate"] = 0.5
        self.assert_invalid(self.mutated(f), "verbotenes Blindheits-Feld")

    def test_neg_rationale_references_lead(self):
        def f(r):
            r[0]["brackets"]["BR3"]["rationale"] = \
                "Wie im Lead-Wert aus PR #2335 begruendet."
        self.assert_invalid(self.mutated(f), "Blindheitsvorfall")

    def test_neg_no_blind_attestation(self):
        def f(r):
            r[0]["provenance"]["blind_attestation"] = False
        self.assert_invalid(self.mutated(f), "blind_attestation")

    def test_neg_pod_size_4p_transfer(self):
        def f(r):
            r[0]["brackets"]["BR3"]["pod_size"] = 4
        self.assert_invalid(self.mutated(f), "pod_size")

    def test_neg_universe_mismatch_wrong_cards(self):
        rows = base_rows()
        uni = universe_of(rows)
        uni[0]["oracle_id"] = "fremde-karte"
        self.assert_invalid(rows, "Universum:", universe=uni)

    def test_neg_universe_with_scores_not_blind_safe(self):
        rows = base_rows()
        uni = universe_of(rows)
        uni[0]["h"] = 50
        self.assert_invalid(rows, "blind-sicher", universe=uni)

    def test_neg_rated_with_reason_code(self):
        def f(r):
            r[0]["brackets"]["BR3"]["reason_code"] = "INSUFFICIENT_EVIDENCE"
        self.assert_invalid(self.mutated(f), "widerspruechlich")

    def test_neg_unknown_commander(self):
        rows = self.mutated(lambda r: r[0].update(commander="OTHER"))
        self.assert_invalid(rows, "commander")


class TestComparePreparedOnly(unittest.TestCase):
    def test_compare_synthetic_field_by_field(self):
        own = base_rows()
        lead = copy.deepcopy(base_rows())
        lead[0]["brackets"]["BR3"]["h"] += 20        # numerische Abweichung
        lead[0]["brackets"]["BR5"] = dict(lead[0]["brackets"]["BR3"],
                                          pod_size=None)
        # BR5: own UNKNOWN vs lead RATED -> Status-Abweichung, kein Delta
        res = cmp.compare(own, lead)
        fields = {(d["bracket"], d["field"]) for d in res["deviations"]}
        self.assertIn(("BR3", "h"), fields)
        self.assertIn(("BR5", "status"), fields)
        br5_h = [d for d in res["deviations"]
                 if d["bracket"] == "BR5" and d["field"] == "h"]
        self.assertTrue(br5_h)
        self.assertIsNone(br5_h[0]["delta_own_minus_lead"])
        # ohne Quelle: keine Abweichung zaehlt als Befund
        self.assertEqual(res["unresolved_no_source"], len(res["deviations"]))

    def test_compare_deviation_with_source(self):
        own = base_rows()
        lead = copy.deepcopy(base_rows())
        lead[0]["brackets"]["BR3"]["h"] += 20
        key = f"TAM|{own[0]['oracle_id']}|BR3|pod6|h"  # synthetische Bracket-Zelle traegt pod_size=6
        res = cmp.compare(own, lead,
                          {key: {"source": "Oracle-Text, synthetisch",
                                 "note": "Test"}})
        sourced = [d for d in res["deviations"]
                   if d["resolution"] == "SOURCED"]
        self.assertEqual(len(sourced), 1)
        self.assertEqual(sourced[0]["source"], "Oracle-Text, synthetisch")

    def test_compare_identical_no_deviations(self):
        res = cmp.compare(base_rows(), base_rows())
        self.assertEqual(res["deviations"], [])
        self.assertEqual(res["cells_both"], 12)

    def test_attestation_gate_blocks_without_completion(self):
        with tempfile.TemporaryDirectory() as td:
            own = Path(td) / "own.jsonl"
            own.write_text("{}\n", encoding="utf-8")
            att = Path(td) / "att.json"
            att.write_text(json.dumps({
                "own_rating_complete": False,
                "lead_not_opened_before_completion": True,
                "completed_at": None, "own_file_sha256": "x"}),
                encoding="utf-8")
            with self.assertRaises(SystemExit) as ctx:
                cmp.check_attestation(att, own)
            self.assertIn("VERGLEICH GESPERRT", str(ctx.exception))


def pod_cell(pod, k1):
    h = v.compute_h(k1, 50, 0, 50)
    return {"status": "RATED", "k1": k1, "k2": 50, "k3": 0, "k4": 50,
            "h": h, "holistic": int(round(h)), "confidence": "medium",
            "rationale": "Synthetische Pod-Begruendung aus Regelfakten.",
            "reason_code": None, "pod_size": pod, "sources": ["synthetic"],
            "delta": None, "g": None, "g_status": "BLIND_ONLY"}


def container_row(commander, i):
    """TAM-Form: Bracket = reiner Pod-Container, kein Bracket-Urteil."""
    return {"commander": commander, "oracle_id": f"pod-{commander}-{i}",
            "card_name": f"Pod {commander} {i}",
            "brackets": {br: {"pods": {"pod5": pod_cell(5, 50),
                                       "pod6": pod_cell(6, 60)}}
                         for br in ("BR3", "BR4", "BR5")},
            "provenance": {"rater_id": "synthetic", "rater_count": 1,
                           "model_version": "syn", "prompt_hash": "syn",
                           "rated_at": "2026-12-12",
                           "blind_attestation": True,
                           "oracle_source": "synthetic"}}


class TestPodNestingNoCellLoss(unittest.TestCase):
    """Fresh-Eye P1: Pod-Zellen duerfen bei Validator/compare nicht
    verloren gehen oder einander ueberschreiben."""

    def test_validator_accepts_pod_container_and_reports_pod_means(self):
        rows = [container_row("TAM", 0), container_row("TAM", 1),
                hc.synthetic_row("CHULANE", 0),
                hc.synthetic_row("CHULANE", 1)]
        res = v.validate_rows(rows, universe_of(rows), expected=EXP)
        self.assertTrue(res["valid"], res["errors"])
        self.assertEqual(res["pod_cells"]["TAM|BR3|pod5"]["rated"], 2)
        self.assertEqual(res["pod_cells"]["TAM|BR3|pod5"]
                         ["mean_h_rated_only"], 50.0)
        self.assertEqual(res["pod_cells"]["TAM|BR3|pod6"]
                         ["mean_h_rated_only"], 54.5)
        # Kein erfundenes podloses TAM-Bracket-h (keine Poolung):
        self.assertIsNone(res["cells"]["TAM|BR3"]["mean_h_rated_only"])
        self.assertEqual(res["cells"]["TAM|BR3"]["rated"], 2)

    def test_validator_rejects_missing_pod6(self):
        rows = [container_row("TAM", 0), container_row("TAM", 1),
                hc.synthetic_row("CHULANE", 0),
                hc.synthetic_row("CHULANE", 1)]
        del rows[0]["brackets"]["BR4"]["pods"]["pod6"]
        res = v.validate_rows(rows, expected=EXP)
        self.assertFalse(res["valid"])
        self.assertTrue(any("pod5+pod6" in e for e in res["errors"]))

    def test_validator_rejects_set_delta_in_blind_cell(self):
        rows = [container_row("TAM", 0), container_row("TAM", 1),
                hc.synthetic_row("CHULANE", 0),
                hc.synthetic_row("CHULANE", 1)]
        rows[0]["brackets"]["BR3"]["pods"]["pod5"]["delta"] = 1.5
        res = v.validate_rows(rows, expected=EXP)
        self.assertFalse(res["valid"])
        self.assertTrue(any("delta=1.5" in e for e in res["errors"]))

    def test_validator_tam_universe_oracle_id_name_only(self):
        rows = [container_row("TAM", 0), container_row("TAM", 1),
                hc.synthetic_row("CHULANE", 0),
                hc.synthetic_row("CHULANE", 1)]
        universe = [{"oracle_id": r["oracle_id"], "name": r["card_name"]}
                    for r in rows if r["commander"] == "TAM"] + \
            [u for u in universe_of(rows) if u["commander"] == "CHULANE"]
        res = v.validate_rows(rows, universe, expected=EXP)
        self.assertTrue(res["valid"], res["errors"])
        self.assertEqual(res["identity_status"], "EXACT")

    def test_compare_expands_pods_without_overwrite(self):
        own = [container_row("TAM", 0)]
        cells = cmp.normalize(own)
        self.assertEqual(len(cells), 6)  # 3 Brackets x pod5/pod6
        self.assertEqual(cells[("TAM", "pod-TAM-0", "BR3", 5)]["h"], 50)
        self.assertEqual(cells[("TAM", "pod-TAM-0", "BR3", 6)]["h"], 54.5)
        lead = copy.deepcopy(own)
        lead[0]["brackets"]["BR3"]["pods"]["pod6"]["h"] = 74.5
        res = cmp.compare(own, lead)
        self.assertEqual(res["cells_both"], 6)
        dev = [d for d in res["deviations"] if d["field"] == "h"]
        self.assertEqual(len(dev), 1)
        self.assertEqual(dev[0]["pod_size"], 6)
        self.assertEqual(dev[0]["delta_own_minus_lead"], -20)

    def test_compare_duplicate_cell_raises_instead_of_losing(self):
        rows = [container_row("TAM", 0), container_row("TAM", 0)]
        with self.assertRaises(ValueError):
            cmp.normalize(rows)

    def test_compare_long_format_keeps_pod_separate(self):
        long_rows = [
            {"commander": "Tam, the Possibility", "oracle_id": "x1",
             "bracket": 3, "pod_size": 5, "K1": 50, "H_r": 50},
            {"commander": "Tam, the Possibility", "oracle_id": "x1",
             "bracket": 3, "pod_size": 6, "K1": 50, "H_r": 55},
        ]
        cells = cmp.normalize(long_rows)
        self.assertEqual(len(cells), 2)
        self.assertEqual(cells[("TAM", "x1", "BR3", 6)]["h"], 55)


class TestCanonicalFile(unittest.TestCase):
    """Echte kanonische Datei im Paket: Zaehler, keine Zellverluste,
    Validator-Fehler exakt die dokumentierte TAM-Klasse."""

    @classmethod
    def setUpClass(cls):
        here = Path(__file__).resolve().parent
        cls.canonical = here / "blind-rating-canonical.jsonl"
        if not cls.canonical.is_file():
            raise unittest.SkipTest("kanonische Datei nicht im Paket")
        cls.rows = v.load_jsonl(cls.canonical)
        cls.universe = v.load_jsonl(here / "tam-universe.jsonl") + \
            v.load_jsonl(here / "chulane-universe.jsonl")

    def test_canonical_counts_and_expansion(self):
        self.assertEqual(len(self.rows), 7978)
        cells = cmp.normalize(self.rows)
        from collections import Counter
        counts = Counter((k[0], k[3]) for k in cells)
        self.assertEqual(counts[("TAM", 5)] + counts[("TAM", 6)], 9894)
        self.assertEqual(counts[("CHULANE", None)], 18987)
        self.assertEqual(counts[("CHULANE", 5)], 18987)
        self.assertEqual(counts[("CHULANE", 6)], 18987)
        self.assertEqual(len(cells), 66855)

    def test_canonical_validator_exact_documented_errors(self):
        res = v.validate_rows(self.rows, self.universe)
        self.assertEqual(res["counts"], {"TAM": 1649, "CHULANE": 6329})
        self.assertEqual(res["identity_status"], "EXACT")
        # INVALID nur durch fehlende TAM-confidence/rationale
        # (9.894 Pod-Zellen x 2), keine andere Fehlerklasse:
        self.assertFalse(res["valid"])
        self.assertEqual(res["error_count"], 19788)
        self.assertTrue(all("confidence" in e or "Begruendung" in e
                            for e in res["errors"]))
        self.assertEqual(res["warning_count"], 18987)
        # Korrigierte TAM-Mittelwerte (H_r je Bracket x Pod):
        means = [res["pod_cells"][f"TAM|{br}|pod{pod}"]
                 ["mean_h_rated_only"]
                 for br in ("BR3", "BR4", "BR5") for pod in (5, 6)]
        self.assertEqual([round(m, 2) for m in means],
                         [57.38, 57.01, 56.51, 56.15, 48.72, 48.36])


if __name__ == "__main__":
    unittest.main()
