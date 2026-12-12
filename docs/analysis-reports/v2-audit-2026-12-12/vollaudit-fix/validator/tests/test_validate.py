import copy
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "validator"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fixtures  # noqa: E402
from v2core import parse_jsonl_strict  # noqa: E402
from validate_v2 import validate_answers  # noqa: E402

# Frozen expectation per synthetic packet, stated explicitly (never copied
# from the packet under test). Binding regressions with mutated packets
# live in test_binding.py.
EXPECTED = {
    "chulane-pilot-v2": ("CHULANE-LANDVALUE-B3-6TO8P-V2", "chulane", "pilot"),
    "tam-mechanics-v2": ("TAM-FUNCTION-B3-4P-V2", "tam", "mechanics"),
    "chulane-edges-v2": ("CHULANE-LANDVALUE-B3-6TO8P-V2", "chulane", "edges"),
    "tam-pairs-v2": ("TAM-FUNCTION-B3-4P-V2", "tam", "pairs"),
}


def bound_validate(packet, rows, expected_model_id=None, expected_deck=None,
                   expected_kind=None):
    model, deck, kind = EXPECTED[packet["packet_id"]]
    return validate_answers(
        packet, rows,
        model if expected_model_id is None else expected_model_id,
        deck if expected_deck is None else expected_deck,
        kind if expected_kind is None else expected_kind)


class ValidateBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ctx = fixtures.build_run(pathlib.Path(cls.tmp.name))
        run = cls.ctx["run_dir"]
        cls.pilot_packet = fixtures.load_json(run / "packets/chulane-pilot.json")
        cls.pilot_rows = fixtures.load_jsonl(
            run / "raw/chulane-rater-a-pilot.jsonl")
        cls.mech_packet = fixtures.load_json(run / "packets/tam-mechanics.json")
        cls.mech_rows = fixtures.load_jsonl(
            run / "raw/tam-rater-a-mechanics.jsonl")
        cls.edge_packet = fixtures.load_json(run / "packets/chulane-edges.json")
        cls.edge_rows = fixtures.load_jsonl(
            run / "raw/chulane-rater-a-edges.jsonl")
        cls.pair_packet = fixtures.load_json(run / "packets/tam-pairs.json")
        cls.pair_rows = fixtures.load_jsonl(run / "raw/tam-rater-a-pairs.jsonl")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def codes(self, report):
        return [i["code"] for i in report["issues"]]


class TestValid(ValidateBase):
    def test_valid_pilot_structure_ok_semantic_not_run(self):
        r = bound_validate(self.pilot_packet, copy.deepcopy(self.pilot_rows))
        self.assertTrue(r["schema_ok"], r["issues"])
        self.assertTrue(r["reference_ok"], r["issues"])
        self.assertEqual(r["semantic_state"], "NOT_RUN")
        self.assertEqual(len(r["normalized"]), 6)

    def test_valid_tasks(self):
        for packet, rows in ((self.mech_packet, self.mech_rows),
                             (self.edge_packet, self.edge_rows),
                             (self.pair_packet, self.pair_rows)):
            r = bound_validate(packet, copy.deepcopy(rows))
            self.assertEqual(r["issues"], [], (packet["packet_kind"], r["issues"]))


class TestRatingNegatives(ValidateBase):
    def mutate(self, fn):
        rows = copy.deepcopy(self.pilot_rows)
        fn(rows)
        return bound_validate(self.pilot_packet, rows)

    def test_no_silent_type_coercion(self):
        for bad in ("50", 50.0, True, None):
            r = self.mutate(lambda rows, b=bad: rows[0]["components"].update(K1=b))
            self.assertIn("COMPONENT_GRID", self.codes(r), bad)
            self.assertFalse(r["schema_ok"])

    def test_wrong_model_version(self):
        r = self.mutate(lambda rows: rows[0].update(
            model_id="CHULANE-LANDVALUE-B3-6TO8P-V1"))
        self.assertIn("MODEL_VERSION", self.codes(r))

    def test_missing_and_duplicate_rows_collected(self):
        def fn(rows):
            rows.append(copy.deepcopy(rows[0]))
            del rows[1]
        r = self.mutate(fn)
        self.assertIn("DUPLICATE_ROW", self.codes(r))
        self.assertIn("MISSING_ROW", self.codes(r))

    def test_extra_row_wrong_target(self):
        def fn(rows):
            extra = copy.deepcopy(rows[0])
            extra["oracle_id"] = "00000000-0000-4000-8000-000000000099"
            rows.append(extra)
        self.assertIn("UNKNOWN_CARD", self.codes(self.mutate(fn)))

    def test_hold_with_score_rejected(self):
        def fn(rows):
            rows[0]["status"] = "HOLD_RULES"
            rows[0]["confidence"] = "low"
            rows[0]["uncertainty"] = "missing rule"
            # components/holistic deliberately left in place
        r = self.mutate(fn)
        self.assertIn("SCORE_ON_HOLD", self.codes(r))

    def test_excluded_with_score_rejected_and_clean_hold_ok(self):
        def fn(rows):
            rows[0].update(status="EXCLUDED", confidence="low",
                           uncertainty="excluded")
        self.assertIn("SCORE_ON_HOLD", self.codes(self.mutate(fn)))

        def clean(rows):
            rows[0].update(status="HOLD_FACTS", confidence="low",
                           uncertainty="missing fact", components=None,
                           holistic=None, notes=None, primary_role=None,
                           secondary_role=None, risk=None,
                           table_sensitivity=None)
        r = self.mutate(clean)
        self.assertEqual(r["issues"], [], r["issues"])
        oid = self.pilot_rows[0]["oracle_id"]
        self.assertIsNone(r["normalized"][oid]["score"])

    def test_unbound_source_citation(self):
        # V1 case: citing a card that is not in this packet.
        def fn(rows):
            rows[0]["claims"][0]["evidence"]["source_id"] = "oath-of-teferi"
        r = self.mutate(fn)
        self.assertIn("UNKNOWN_SOURCE", self.codes(r))
        self.assertFalse(r["reference_ok"])
        self.assertTrue(r["schema_ok"])  # layers stay separate

    def test_wrong_face_and_field(self):
        def fn(rows):
            rows[0]["claims"][0]["evidence"]["face_id"] = "back"
            rows[1]["claims"][0]["evidence"]["field"] = "flavor_text"
        codes = self.codes(self.mutate(fn))
        self.assertIn("UNKNOWN_FACE", codes)
        self.assertIn("UNKNOWN_FIELD", codes)

    def test_span_not_literal_and_too_short(self):
        def fn(rows):
            rows[0]["claims"][0]["evidence"]["span"] = \
                "Whenever you cast a creature spell, draw two cards"
            rows[1]["claims"][0]["evidence"]["span"] = "draw"
        codes = self.codes(self.mutate(fn))
        self.assertIn("SPAN_NOT_LITERAL", codes)
        self.assertIn("SPAN_TOO_SHORT", codes)

    def test_free_form_basis_string_rejected(self):
        # V1 case: basis="rule_facts RF-MDFC" instead of structured evidence.
        def fn(rows):
            rows[0]["claims"][0]["evidence"] = {
                "basis": "rule_facts RF-MDFC", "quote": "x"}
        self.assertIn("BAD_EVIDENCE", self.codes(self.mutate(fn)))

    def test_unknown_fact_id(self):
        def fn(rows):
            rows[0]["claims"][0]["evidence"] = {"fact_id": "RF-NOPE",
                                                "span": "some literal text"}
        self.assertIn("UNKNOWN_FACT", self.codes(self.mutate(fn)))

    def test_all_errors_collected_with_ids(self):
        def fn(rows):
            rows[0]["components"]["K1"] = "50"
            rows[1]["model_id"] = "WRONG"
            rows[2]["claims"][0]["evidence"]["source_id"] = "nope"
        r = self.mutate(fn)
        self.assertGreaterEqual(len(r["issues"]), 3)
        ids = {i["id"] for i in r["issues"]}
        self.assertTrue(any(self.pilot_rows[0]["oracle_id"] in i for i in ids))

    def test_extra_and_missing_fields(self):
        def fn(rows):
            rows[0]["surprise"] = 1
            del rows[1]["reason"]
        codes = self.codes(self.mutate(fn))
        self.assertIn("EXTRA_FIELD", codes)
        self.assertIn("MISSING_FIELD", codes)

    def test_duplicate_json_key_rejected(self):
        rows, issues = parse_jsonl_strict('{"a": 1, "a": 2}\n', "x")
        self.assertEqual(rows, [])
        self.assertIn("INVALID_JSON", issues.codes())


class TestTaskNegatives(ValidateBase):
    def test_typed_vector_type_errors(self):
        rows = copy.deepcopy(self.mech_rows)
        rows[0]["answer"]["amount"] = "2"        # string, not int
        rows[0]["answer"]["target"] = "planeswalker"  # unknown enum
        rows[1]["answer"]["cost"] = "2R"         # not a cost string
        rows[1]["answer"]["conditions"] = ["bogus_code"]
        r = bound_validate(self.mech_packet, rows)
        codes = self.codes(r)
        self.assertGreaterEqual(codes.count("TYPE_MISMATCH"), 2)
        self.assertIn("ENUM_VALUE", codes)

    def test_bool_is_not_int_and_int_is_not_bool(self):
        rows = copy.deepcopy(self.edge_rows)
        rows[0]["answers"]["6"]["draws"] = True
        rows[0]["answers"]["8"]["triggers"] = 1
        r = bound_validate(self.edge_packet, rows)
        self.assertGreaterEqual(self.codes(r).count("TYPE_MISMATCH"), 2)

    def test_edge_string_instead_of_object_v1_case(self):
        # V1 Chulane B E01-E12: six/eight as wrong JSON type.
        rows = copy.deepcopy(self.edge_rows)
        rows[0]["answers"]["6"] = "5 draws"
        rows[0]["answers"]["8"] = {"draws": "7", "triggers": True}
        r = bound_validate(self.edge_packet, rows)
        self.assertIn("NOT_OBJECT", self.codes(r))
        self.assertIn("TYPE_MISMATCH", self.codes(r))
        self.assertFalse(r["schema_ok"])

    def test_edge_missing_context(self):
        rows = copy.deepcopy(self.edge_rows)
        del rows[0]["answers"]["8"]
        r = bound_validate(self.edge_packet, rows)
        self.assertIn("MISSING_FIELD", self.codes(r))

    def test_task_hold_with_answer(self):
        rows = copy.deepcopy(self.mech_rows)
        rows[0]["status"] = "HOLD"  # answer left in place
        r = bound_validate(self.mech_packet, rows)
        self.assertIn("SCORE_ON_HOLD", self.codes(r))

    def test_pair_bad_choice_and_missing_task(self):
        rows = copy.deepcopy(self.pair_rows)
        rows[0]["choice"] = "LEFT"
        del rows[1]
        codes = self.codes(bound_validate(self.pair_packet, rows))
        self.assertIn("BAD_CHOICE", codes)
        self.assertIn("MISSING_ROW", codes)

    def test_packet_model_and_digest_tamper(self):
        packet = copy.deepcopy(self.pilot_packet)
        packet["cards"][0]["facts"]["name"] = "Tampered"
        r = bound_validate(packet, copy.deepcopy(self.pilot_rows),
                             expected_model_id="OTHER-MODEL-V2")
        codes = self.codes(r)
        self.assertIn("ORACLE_DIGEST", codes)
        self.assertIn("MODEL_VERSION", codes)


if __name__ == "__main__":
    unittest.main()
