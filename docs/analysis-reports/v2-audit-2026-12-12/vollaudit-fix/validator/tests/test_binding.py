"""Lane-A regressions: claim identity + mandatory model/deck/kind binding.

Closes R1/R2 of v2-gesamtbestand-audit-2026-12-12/strict-pipeline.md:
a claim citing a foreign card (same packet, or an extra registry card
outside cards[]) was accepted, and a bare validator run without an
expected model/kind accepted a consistently wrong packet+rows pair.
Expectations below are stated explicitly from the frozen contract values,
never copied from the packet under test. Synthetic fixtures only.
"""
import copy
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "validator"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fixtures  # noqa: E402
from v2core import Issues, digest_obj  # noqa: E402
from validate_v2 import (check_claims, validate_answers, validate_packet,  # noqa: E402
                         validate_rating_rows, validate_task_rows)

TECH = pathlib.Path(__file__).resolve().parent.parent
CHULANE_MODEL = "CHULANE-LANDVALUE-B3-6TO8P-V2"
TAM_MODEL = "TAM-FUNCTION-B3-4P-V2"
SPAN = "Whenever you cast a creature spell, draw a card"


def card_claim(source_id, claim_id="c1"):
    return {"claim_id": claim_id, "text": "Draw trigger on creature cast.",
            "evidence": {"source_id": source_id, "face_id": "front",
                         "field": "oracle_text", "span": SPAN}}


class BindingBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ctx = fixtures.build_run(pathlib.Path(cls.tmp.name))
        run = cls.ctx["run_dir"]
        cls.packet = fixtures.load_json(run / "packets/chulane-pilot.json")
        cls.rows = fixtures.load_jsonl(run / "raw/chulane-rater-a-pilot.jsonl")
        cls.retest_packet = fixtures.load_json(
            run / "packets/chulane-retest.json")
        cls.retest_rows = fixtures.load_jsonl(
            run / "raw/chulane-rater-a-retest.jsonl")
        cls.tam_packet = fixtures.load_json(run / "packets/tam-pilot.json")
        cls.tam_rows = fixtures.load_jsonl(run / "raw/tam-rater-a-pilot.jsonl")
        cls.mech_packet = fixtures.load_json(run / "packets/tam-mechanics.json")
        cls.mech_rows = fixtures.load_jsonl(
            run / "raw/tam-rater-a-mechanics.jsonl")
        cls.pair_packet = fixtures.load_json(run / "packets/tam-pairs.json")
        cls.pair_rows = fixtures.load_jsonl(run / "raw/tam-rater-a-pairs.jsonl")
        cls.run_dir = run

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def codes(self, report):
        return [i["code"] for i in report["issues"]]

    def validate(self, packet=None, rows=None, model=CHULANE_MODEL,
                 deck="chulane", kind="pilot"):
        return validate_answers(
            copy.deepcopy(self.packet if packet is None else packet),
            copy.deepcopy(self.rows if rows is None else rows),
            model, deck, kind)

    def mutated(self, fn, packet=None, rows=None, **binding):
        pkt = copy.deepcopy(self.packet if packet is None else packet)
        rws = copy.deepcopy(self.rows if rows is None else rows)
        fn(pkt, rws)
        return self.validate(pkt, rws, **binding)


class TestClaimIdentity(BindingBase):
    def test_baseline_own_card_claim_valid_and_bound(self):
        r = self.validate()
        self.assertEqual(r["issues"], [], r["issues"])
        self.assertTrue(r["binding_ok"])
        self.assertEqual(r["binding"], {
            "expected_model_id": CHULANE_MODEL, "expected_deck": "chulane",
            "expected_kind": "pilot", "packet_model_id": CHULANE_MODEL,
            "packet_deck": "chulane", "packet_kind": "pilot"})
        self.assertEqual(r["semantic_state"], "NOT_RUN")
        self.assertEqual(len(r["normalized"]), 6)

    def test_foreign_card_same_packet_rejected(self):
        r = self.mutated(lambda p, rows: rows[0].update(
            claims=[card_claim("chulane-card-1")]))
        self.assertIn("CLAIM_CARD_MISMATCH", self.codes(r))
        self.assertIn("NO_CARD_EVIDENCE", self.codes(r))
        self.assertFalse(r["reference_ok"])
        self.assertTrue(r["binding_ok"])  # distinct failure layer
        self.assertNotIn(self.rows[0]["oracle_id"], r["normalized"])

    def test_extra_registry_card_outside_cards_rejected(self):
        def fn(p, rows):
            src = {"source_id": "extra-card", "kind": "card",
                   "oracle_id": "00000000-0000-4000-8000-000000000077",
                   "fact_id": None, "authority": "probe",
                   "faces": [{"face_id": "front",
                              "fields": {"oracle_text": SPAN}}]}
            src["source_sha256"] = digest_obj(src)
            p["sources"].append(src)
            rows[0]["claims"] = [card_claim("extra-card")]
        r = self.mutated(fn)
        self.assertIn("CLAIM_CARD_MISMATCH", self.codes(r))
        self.assertIn("NO_CARD_EVIDENCE", self.codes(r))

    def test_own_plus_foreign_claim_still_rejected(self):
        # An own-card claim does not launder additional foreign evidence.
        r = self.mutated(lambda p, rows: rows[0]["claims"].append(
            card_claim("chulane-card-1", claim_id="c2")))
        self.assertIn("CLAIM_CARD_MISMATCH", self.codes(r))
        self.assertNotIn("NO_CARD_EVIDENCE", self.codes(r))
        self.assertNotIn(self.rows[0]["oracle_id"], r["normalized"])

    def test_foreign_plus_noncard_claims_still_no_own_evidence(self):
        def fn(p, rows):
            rows[0]["claims"] = [
                card_claim("chulane-card-1"),
                card_claim("chulane-commander", claim_id="c2"),
                {"claim_id": "c3", "text": "Target rule.",
                 "evidence": {"fact_id": "RF-TARGETS",
                              "span": "A spell with a target that has "
                                      "become illegal"}}]
        r = self.mutated(fn)
        self.assertIn("CLAIM_CARD_MISMATCH", self.codes(r))
        self.assertIn("NO_CARD_EVIDENCE", self.codes(r))

    def test_own_plus_commander_guide_fact_claims_valid(self):
        def fn(p, rows):
            rows[0]["claims"] += [
                card_claim("chulane-commander", claim_id="c2"),
                {"claim_id": "c3", "text": "Guide rule.",
                 "evidence": {"source_id": "chulane-guide",
                              "face_id": "main", "field": "text",
                              "span": "Guide: rate K1 base effect"}},
                {"claim_id": "c4", "text": "Target rule.",
                 "evidence": {"fact_id": "RF-TARGETS",
                              "span": "A spell with a target that has "
                                      "become illegal"}}]
        r = self.mutated(fn)
        self.assertEqual(r["issues"], [], r["issues"])

    def test_noncard_only_claims_are_no_substitute(self):
        variants = {
            "commander": [card_claim("chulane-commander")],
            "guide": [{"claim_id": "c1", "text": "Guide rule.",
                       "evidence": {"source_id": "chulane-guide",
                                    "face_id": "main", "field": "text",
                                    "span": "Guide: rate K1 base effect"}}],
            "fact": [{"claim_id": "c1", "text": "Target rule.",
                      "evidence": {"fact_id": "RF-TARGETS",
                                   "span": "A spell with a target that "
                                           "has become illegal"}}],
            "empty": [],
        }
        for name, claims in variants.items():
            with self.subTest(variant=name):
                r = self.mutated(lambda p, rows, c=claims:
                                 rows[0].update(claims=copy.deepcopy(c)))
                self.assertIn("NO_CARD_EVIDENCE", self.codes(r))
                self.assertNotIn("CLAIM_CARD_MISMATCH", self.codes(r))

    def clean_hold(self, rows, status="HOLD_RULES", claims=None):
        rows[0].update(status=status, confidence="low",
                       uncertainty="rule missing", components=None,
                       holistic=None, notes=None, primary_role=None,
                       secondary_role=None, risk=None,
                       table_sensitivity=None)
        if claims is not None:
            rows[0]["claims"] = claims

    def test_hold_and_excluded_foreign_claim_rejected(self):
        for status in ("HOLD_RULES", "HOLD_FACTS", "EXCLUDED"):
            with self.subTest(status=status):
                r = self.mutated(lambda p, rows, s=status: self.clean_hold(
                    rows, status=s, claims=[card_claim("chulane-card-1")]))
                self.assertIn("CLAIM_CARD_MISMATCH", self.codes(r))
                self.assertNotIn(self.rows[0]["oracle_id"], r["normalized"])

    def test_hold_own_claim_and_empty_claims_unchanged(self):
        # R3 stays a contract decision: HOLD evidence is not made mandatory
        # here, but a claim that is present must cite the rated card.
        r = self.mutated(lambda p, rows: self.clean_hold(rows))
        self.assertEqual(r["issues"], [], r["issues"])
        r = self.mutated(lambda p, rows: self.clean_hold(rows, claims=[]))
        self.assertEqual(r["issues"], [], r["issues"])

    def test_retest_claim_to_card_outside_retest_cards_rejected(self):
        # Vollaudit F01: the retest packet registry no longer carries
        # card sources outside its cards[] (extra card source =
        # SOURCE_CARD_NOT_IN_PACKET), so citing card-5 in a retest row
        # for card-0 is an unbound source with no own-card evidence.
        r = self.mutated(
            lambda p, rows: rows[0].update(
                claims=[card_claim("chulane-card-5")]),
            packet=self.retest_packet, rows=self.retest_rows, kind="retest")
        self.assertIn("UNKNOWN_SOURCE", self.codes(r))
        self.assertIn("NO_CARD_EVIDENCE", self.codes(r))

    def test_tam_foreign_claim_rejected(self):
        r = self.mutated(
            lambda p, rows: rows[0].update(claims=[card_claim("tam-card-1")]),
            packet=self.tam_packet, rows=self.tam_rows,
            model=TAM_MODEL, deck="tam")
        self.assertIn("CLAIM_CARD_MISMATCH", self.codes(r))

    def test_unknown_row_card_claim_is_mismatch(self):
        def fn(p, rows):
            rows[0]["oracle_id"] = "00000000-0000-4000-8000-000000000099"
        r = self.mutated(fn)
        self.assertIn("UNKNOWN_CARD", self.codes(r))
        self.assertIn("CLAIM_CARD_MISMATCH", self.codes(r))

    def test_duplicate_card_source_same_oracle_rejected(self):
        # Same rated oracle_id under a second source_id with different
        # text would make claim identity ambiguous.
        def fn(p, rows):
            src = copy.deepcopy(
                next(s for s in p["sources"]
                     if s["source_id"] == "chulane-card-0"))
            src["source_id"] = "chulane-card-0-copy"
            src["faces"][0]["fields"]["oracle_text"] = \
                "Whenever you cast a creature spell, draw a card. " \
                "Invented extra sentence."
            src["source_sha256"] = digest_obj(
                {k: v for k, v in src.items() if k != "source_sha256"})
            p["sources"].append(src)
            rows[0]["claims"] = [card_claim("chulane-card-0-copy")]
        r = self.mutated(fn)
        self.assertIn("DUPLICATE_CARD_SOURCE", self.codes(r))
        self.assertIn("UNKNOWN_SOURCE", self.codes(r))
        self.assertFalse(r["reference_ok"])

    def test_relabeled_source_kind_does_not_fake_own_evidence(self):
        # Commander source relabeled kind=card still cites a foreign
        # oracle_id; own card relabeled kind=commander is no card claim.
        def commander_as_card(p, rows):
            src = next(s for s in p["sources"]
                       if s["source_id"] == "chulane-commander")
            src["kind"] = "card"
            src["source_sha256"] = digest_obj(
                {k: v for k, v in src.items() if k != "source_sha256"})
            rows[0]["claims"] = [card_claim("chulane-commander")]
        r = self.mutated(commander_as_card)
        self.assertIn("CLAIM_CARD_MISMATCH", self.codes(r))
        self.assertIn("NO_CARD_EVIDENCE", self.codes(r))

        def own_as_commander(p, rows):
            src = next(s for s in p["sources"]
                       if s["source_id"] == "chulane-card-0")
            src["kind"] = "commander"
            src["source_sha256"] = digest_obj(
                {k: v for k, v in src.items() if k != "source_sha256"})
        r = self.mutated(own_as_commander)
        self.assertIn("NO_CARD_EVIDENCE", self.codes(r))
        self.assertIn("CARD_SOURCE_MISSING", self.codes(r))

    def test_task_claims_have_no_rated_card_identity(self):
        # Pairs may cite either compared card; binding still applies to the
        # packet (model/deck/kind), identity binding does not.
        rows = copy.deepcopy(self.pair_rows)
        rows[0]["claims"] = [card_claim("tam-card-1")]
        r = validate_answers(copy.deepcopy(self.pair_packet), rows,
                             TAM_MODEL, "tam", "pairs")
        self.assertEqual(r["issues"], [], r["issues"])


class TestMandatoryBinding(BindingBase):
    def test_consistent_wrong_model_rejected(self):
        def fn(p, rows):
            p["model_id"] = "WRONG-MODEL-V2"
            for row in rows:
                row["model_id"] = "WRONG-MODEL-V2"
        r = self.mutated(fn)
        self.assertIn("MODEL_VERSION", self.codes(r))
        self.assertFalse(r["binding_ok"])
        self.assertFalse(r["reference_ok"])

    def test_packet_kind_mismatch_both_directions(self):
        r = self.mutated(lambda p, rows: p.update(packet_kind="retest"))
        self.assertIn("PACKET_KIND_MISMATCH", self.codes(r))
        self.assertFalse(r["binding_ok"])
        r = self.validate(kind="retest")
        self.assertIn("PACKET_KIND_MISMATCH", self.codes(r))

    def test_deck_mismatch(self):
        r = self.validate(packet=self.tam_packet, rows=self.tam_rows,
                          model=TAM_MODEL, deck="chulane")
        self.assertIn("DECK_MISMATCH", self.codes(r))
        self.assertNotIn("MODEL_VERSION", self.codes(r))
        self.assertFalse(r["binding_ok"])

    def test_missing_or_invalid_expectations_fail_closed(self):
        cases = [
            ({"model": None}, "EXPECTED_MODEL_ID_INVALID"),
            ({"model": ""}, "EXPECTED_MODEL_ID_INVALID"),
            ({"model": "   "}, "EXPECTED_MODEL_ID_INVALID"),
            ({"model": 42}, "EXPECTED_MODEL_ID_INVALID"),
            ({"model": ["x"]}, "EXPECTED_MODEL_ID_INVALID"),
            ({"deck": None}, "EXPECTED_DECK_INVALID"),
            ({"deck": "bogus"}, "EXPECTED_DECK_INVALID"),
            ({"deck": ["tam"]}, "EXPECTED_DECK_INVALID"),
            ({"kind": None}, "EXPECTED_KIND_INVALID"),
            ({"kind": "bogus"}, "EXPECTED_KIND_INVALID"),
            ({"kind": ["pilot"]}, "EXPECTED_KIND_INVALID"),
        ]
        for binding, code in cases:
            with self.subTest(binding=binding):
                r = self.validate(**binding)
                self.assertIn(code, self.codes(r))
                self.assertFalse(r["binding_ok"])
                self.assertFalse(r["reference_ok"])
        r = self.validate(model=None, deck=None, kind=None)
        for code in ("EXPECTED_MODEL_ID_INVALID", "EXPECTED_DECK_INVALID",
                     "EXPECTED_KIND_INVALID"):
            self.assertIn(code, self.codes(r))

    def test_invalid_expectation_matching_invalid_packet_no_pass(self):
        r = self.mutated(lambda p, rows: p.update(deck="bogus"), deck="bogus")
        self.assertIn("EXPECTED_DECK_INVALID", self.codes(r))
        self.assertIn("BAD_DECK", self.codes(r))
        r = self.mutated(lambda p, rows: p.update(packet_kind="bogus"),
                         kind="bogus")
        self.assertIn("EXPECTED_KIND_INVALID", self.codes(r))
        self.assertIn("BAD_PACKET_KIND", self.codes(r))

        def empty_model(p, rows):
            p["model_id"] = ""
            for row in rows:
                row["model_id"] = ""
        r = self.mutated(empty_model, model="")
        self.assertIn("EXPECTED_MODEL_ID_INVALID", self.codes(r))
        self.assertIn("BAD_MODEL_ID", self.codes(r))
        self.assertFalse(r["binding_ok"])

    def test_expectation_not_stripped_or_coerced(self):
        r = self.validate(model=f" {CHULANE_MODEL} ")
        self.assertIn("MODEL_VERSION", self.codes(r))

    def test_omitting_expectations_is_type_error(self):
        packet, rows = copy.deepcopy(self.packet), copy.deepcopy(self.rows)
        with self.assertRaises(TypeError):
            validate_answers(packet, rows)
        with self.assertRaises(TypeError):
            validate_answers(packet, rows, CHULANE_MODEL)
        with self.assertRaises(TypeError):
            validate_packet(packet)
        with self.assertRaises(TypeError):
            validate_rating_rows(packet, rows)
        with self.assertRaises(TypeError):
            validate_task_rows(packet, rows)
        with self.assertRaises(TypeError):
            check_claims([], {}, {}, Issues(), "x")

    def test_direct_entry_points_cannot_bypass_binding(self):
        packet, rows = copy.deepcopy(self.packet), copy.deepcopy(self.rows)
        _, issues = validate_rating_rows(
            packet, rows, "WRONG-MODEL-V2", "chulane", "pilot")
        self.assertIn("MODEL_VERSION", issues.codes())
        issues, _, _ = validate_packet(packet, CHULANE_MODEL, "tam", "pilot")
        self.assertIn("DECK_MISMATCH", issues.codes())
        _, issues = validate_task_rows(
            copy.deepcopy(self.mech_packet), copy.deepcopy(self.mech_rows),
            TAM_MODEL, "tam", "pairs")
        self.assertIn("PACKET_KIND_MISMATCH", issues.codes())

    def test_task_packet_model_and_kind_binding(self):
        r = validate_answers(copy.deepcopy(self.mech_packet),
                             copy.deepcopy(self.mech_rows),
                             "WRONG-MODEL-V2", "tam", "mechanics")
        self.assertIn("MODEL_VERSION", self.codes(r))
        self.assertFalse(r["binding_ok"])

    def test_non_object_packet_is_not_binding_ok(self):
        r = validate_answers(["not", "a", "packet"], [],
                             CHULANE_MODEL, "chulane", "pilot")
        self.assertIn("NOT_OBJECT", self.codes(r))
        self.assertFalse(r["binding_ok"])
        self.assertFalse(r["schema_ok"])

    def test_all_fixture_packets_valid_under_explicit_binding(self):
        # 9 packets: tam+chulane x pilot/retest/pairs/mechanics + chulane
        # edges, each with its contract model/deck/kind stated explicitly.
        run = self.run_dir
        checked = 0
        for deck, model in (("tam", TAM_MODEL), ("chulane", CHULANE_MODEL)):
            kinds = ["pilot", "retest", "pairs", "mechanics"] + \
                (["edges"] if deck == "chulane" else [])
            for kind in kinds:
                packet = fixtures.load_json(
                    run / f"packets/{deck}-{kind}.json")
                rows = fixtures.load_jsonl(
                    run / f"raw/{deck}-rater-a-{kind}.jsonl")
                r = validate_answers(packet, rows, model, deck, kind)
                self.assertEqual(r["issues"], [], (deck, kind, r["issues"]))
                self.assertTrue(r["binding_ok"], (deck, kind))
                checked += 1
        self.assertEqual(checked, 9)


class TestMalformedIdentityFields(BindingBase):
    """JSON-shaped but wrong-typed identity fields fail with issues,
    never with a crash (no report would be worse than a FAIL report)."""

    def test_unhashable_row_oracle_id(self):
        r = self.mutated(lambda p, rows: rows[0].update(oracle_id=["x"]))
        self.assertIn("UNKNOWN_CARD", self.codes(r))
        self.assertIn("CLAIM_CARD_MISMATCH", self.codes(r))

    def test_unhashable_claim_id_and_role(self):
        r = self.mutated(lambda p, rows: rows[0]["claims"][0].update(
            claim_id=["c1"]))
        self.assertIn("BAD_CLAIM_ID", self.codes(r))
        r = self.mutated(lambda p, rows: rows[0].update(primary_role=["x"]))
        self.assertIn("BAD_ROLE", self.codes(r))

    def test_unhashable_packet_card_and_task_ids(self):
        r = self.mutated(lambda p, rows: p["cards"][0].update(
            oracle_id=["x"]))
        self.assertIn("BAD_ORACLE_ID", self.codes(r))
        rows = copy.deepcopy(self.pair_rows)
        rows[0]["task_id"] = ["x"]
        r = validate_answers(copy.deepcopy(self.pair_packet), rows,
                             TAM_MODEL, "tam", "pairs")
        self.assertIn("UNKNOWN_TASK", self.codes(r))

    def test_missing_nested_fields_do_not_crash(self):
        r = self.mutated(lambda p, rows: rows[0]["claims"][0].pop("text"))
        self.assertIn("MISSING_FIELD", self.codes(r))
        r = self.mutated(lambda p, rows: p["sources"][0].pop("kind"))
        self.assertIn("MISSING_FIELD", self.codes(r))
        r = self.mutated(
            lambda p, rows: p["sources"][3]["faces"][0].pop("fields"))
        self.assertIn("MISSING_FIELD", self.codes(r))


class TestBindingCli(BindingBase):
    def run_cli(self, packet_obj, rows, extra, raw_text=None):
        root = pathlib.Path(tempfile.mkdtemp(dir=self.tmp.name))
        pf, rf, of = root / "p.json", root / "r.jsonl", root / "out.json"
        pf.write_text(json.dumps(packet_obj), encoding="utf-8")
        rf.write_text(raw_text if raw_text is not None else
                      "".join(json.dumps(r) + "\n" for r in rows),
                      encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run(
            [sys.executable, str(TECH / "validator" / "validate_v2.py"), str(pf), str(rf),
             *extra, "--out", str(of)],
            cwd="/tmp", env=env, capture_output=True, text=True, timeout=120)
        report = json.loads(of.read_text(encoding="utf-8")) \
            if of.exists() else None
        return proc, report

    BINDING = ["--expected-model-id", CHULANE_MODEL,
               "--expected-deck", "chulane", "--expected-kind", "pilot"]

    def test_bare_cli_refused_no_report_no_structure_ok(self):
        proc, report = self.run_cli(self.packet, self.rows, [])
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIsNone(report)
        self.assertNotIn("STRUCTURE_OK", proc.stdout)
        for flag in ("--expected-model-id", "--expected-deck",
                     "--expected-kind"):
            self.assertIn(flag, proc.stderr)

    def test_cli_missing_any_single_binding_flag_refused(self):
        for drop in (0, 2, 4):  # flag positions in BINDING pairs
            with self.subTest(drop=self.BINDING[drop]):
                extra = self.BINDING[:drop] + self.BINDING[drop + 2:]
                proc, report = self.run_cli(self.packet, self.rows, extra)
                self.assertEqual(proc.returncode, 2,
                                 proc.stdout + proc.stderr)
                self.assertIsNone(report)

    def test_cli_consistent_wrong_model_and_kind_fail(self):
        packet, rows = copy.deepcopy(self.packet), copy.deepcopy(self.rows)
        packet["model_id"] = "WRONG-MODEL-V2"
        packet["packet_kind"] = "retest"
        for row in rows:
            row["model_id"] = "WRONG-MODEL-V2"
        proc, report = self.run_cli(packet, rows, self.BINDING)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn('"state": "FAIL"', proc.stdout)
        self.assertIn('"binding_ok": false', proc.stdout)
        codes = [i["code"] for i in report["issues"]]
        self.assertIn("MODEL_VERSION", codes)
        self.assertIn("PACKET_KIND_MISMATCH", codes)
        self.assertFalse(report["binding_ok"])
        self.assertEqual(report["binding"]["expected_model_id"],
                         CHULANE_MODEL)
        self.assertEqual(report["binding"]["packet_model_id"],
                         "WRONG-MODEL-V2")

    def test_cli_foreign_claim_fail(self):
        rows = copy.deepcopy(self.rows)
        rows[0]["claims"] = [card_claim("chulane-card-1")]
        proc, report = self.run_cli(self.packet, rows, self.BINDING)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        codes = [i["code"] for i in report["issues"]]
        self.assertIn("CLAIM_CARD_MISMATCH", codes)
        self.assertIn("NO_CARD_EVIDENCE", codes)

    def test_cli_invalid_expectation_values_fail_with_report(self):
        cases = [
            (["--expected-model-id", "", "--expected-deck", "chulane",
              "--expected-kind", "pilot"], "EXPECTED_MODEL_ID_INVALID"),
            (["--expected-model-id", CHULANE_MODEL, "--expected-deck",
              "bogus", "--expected-kind", "pilot"], "EXPECTED_DECK_INVALID"),
            (["--expected-model-id", CHULANE_MODEL, "--expected-deck",
              "chulane", "--expected-kind", "bogus"],
             "EXPECTED_KIND_INVALID"),
        ]
        for extra, code in cases:
            with self.subTest(code=code):
                proc, report = self.run_cli(self.packet, self.rows, extra)
                self.assertEqual(proc.returncode, 1,
                                 proc.stdout + proc.stderr)
                self.assertIn(code, [i["code"] for i in report["issues"]])
                self.assertFalse(report["binding_ok"])

    def test_cli_zero_data_never_structure_ok(self):
        packet = copy.deepcopy(self.packet)
        packet["cards"] = []
        proc, report = self.run_cli(packet, [], self.BINDING, raw_text="")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("BAD_CARDS", [i["code"] for i in report["issues"]])
        proc, report = self.run_cli(self.packet, [], self.BINDING,
                                    raw_text="")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("MISSING_ROW", [i["code"] for i in report["issues"]])


if __name__ == "__main__":
    unittest.main()
