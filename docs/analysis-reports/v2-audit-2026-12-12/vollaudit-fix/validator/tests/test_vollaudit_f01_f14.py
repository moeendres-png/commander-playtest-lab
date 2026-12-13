"""Negative tests for Vollaudit findings F01-F14 (2026-12-12).

Each finding gets the audit probe plus variants; positive controls prove
the stricter validators still accept well-formed synthetic input.
Synthetic only: no real cards, scores, seed or draw.
"""
import copy
import os
import pathlib
import subprocess
import sys
import unittest
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "validator"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import freeze_pipeline as f  # noqa: E402
import evaluate_v2 as e  # noqa: E402
from v2core import digest_obj, sha256_bytes  # noqa: E402
from validate_v2 import validate_answers  # noqa: E402

ATT = sha256_bytes(b"attestation document (test fixture)")


def rebind(p, en):
    en["packet_sha256"] = digest_obj(p)


def rehash_source(src):
    src["source_sha256"] = digest_obj(
        {k: v for k, v in src.items() if k != "source_sha256"})


class PacketBase(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.en = f._synthetic_packet()

    def issues(self, p=None, r=None, en=None, **kw):
        return f.strict_rating_issues(p or self.p, r or self.r,
                                      en or self.en, **kw)


class TestF01SourceFactsBinding(PacketBase):
    def test_control_valid(self):
        self.assertEqual(self.issues(), [])

    def test_invented_oracle_text_recomputed_hash_rejected(self):
        p, r, en = copy.deepcopy((self.p, self.r, self.en))
        src = next(s for s in p["sources"] if s["source_id"] == "tam-card-0")
        src["faces"][0]["fields"]["oracle_text"] = \
            "Whenever you cast a creature spell, draw ten cards."
        rehash_source(src)
        r[0]["claims"][0]["evidence"]["span"] = "draw ten cards"
        rebind(p, en)
        errs = self.issues(p, r, en)
        self.assertTrue(any("SOURCE_FACTS_MISMATCH" in x for x in errs), errs)

    def test_consistent_facts_and_source_change_needs_external_digest(self):
        # Attacker changes facts AND source consistently + all self-hashes:
        # only the externally registered digest catches it.
        p, r, en = copy.deepcopy((self.p, self.r, self.en))
        new_text = "Whenever you cast a creature spell, draw ten cards."
        p["cards"][0]["facts"]["oracle_text"] = new_text
        p["cards"][0]["oracle_digest"] = digest_obj(p["cards"][0]["facts"])
        r[0]["oracle_digest"] = p["cards"][0]["oracle_digest"]
        src = next(s for s in p["sources"] if s["source_id"] == "tam-card-0")
        src["faces"][0]["fields"]["oracle_text"] = new_text
        rehash_source(src)
        r[0]["claims"][0]["evidence"]["span"] = "draw ten cards"
        en["expected_oracle_digests"] = {
            c["oracle_id"]: c["oracle_digest"] for c in self.p["cards"]}
        rebind(p, en)
        errs = self.issues(p, r, en)
        self.assertTrue(any("ORACLE_DIGEST_UNREGISTERED" in x for x in errs),
                        errs)

    def test_guide_source_mismatch_rejected(self):
        p, r, en = copy.deepcopy((self.p, self.r, self.en))
        src = next(s for s in p["sources"] if s["kind"] == "guide")
        src["faces"][0]["fields"]["text"] = "Invented guide: rate generously."
        rehash_source(src)
        rebind(p, en)
        self.assertTrue(any("GUIDE_SOURCE_MISMATCH" in x
                            for x in self.issues(p, r, en)))

    def test_extra_card_source_outside_cards_rejected(self):
        p, r, en = copy.deepcopy((self.p, self.r, self.en))
        src = copy.deepcopy(p["sources"][-1])
        src["source_id"] = "tam-card-extra"
        src["oracle_id"] = str(uuid.UUID(int=31337))
        rehash_source(src)
        p["sources"].append(src)
        rebind(p, en)
        self.assertTrue(any("SOURCE_CARD_NOT_IN_PACKET" in x
                            for x in self.issues(p, r, en)))

    def test_multiface_exact_derivation(self):
        p, r, en = copy.deepcopy((self.p, self.r, self.en))
        card = p["cards"][0]
        card["facts"] = {
            "oracle_id": card["oracle_id"], "name": "Synthetic DFC",
            "layout": "transform",
            "faces": [
                {"face_id": "front", "name": "Synthetic DFC",
                 "oracle_text": "Whenever you cast a creature spell, draw a card.",
                 "mana_cost": "{2}{G}", "type_line": "Creature — Elf"},
                {"face_id": "back", "name": "Synthetic DFC Back",
                 "oracle_text": "Draw a card at upkeep.",
                 "type_line": "Creature — Elf Druid"}]}
        card["oracle_digest"] = digest_obj(card["facts"])
        r[0]["oracle_digest"] = card["oracle_digest"]
        src = next(s for s in p["sources"] if s["source_id"] == "tam-card-0")
        src["faces"] = [
            {"face_id": "front",
             "fields": {"name": "Synthetic DFC",
                        "oracle_text": "Whenever you cast a creature spell, draw a card.",
                        "mana_cost": "{2}{G}", "type_line": "Creature — Elf"}},
            {"face_id": "back",
             "fields": {"name": "Synthetic DFC Back",
                        "oracle_text": "Draw a card at upkeep.",
                        "type_line": "Creature — Elf Druid"}}]
        rehash_source(src)
        rebind(p, en)
        self.assertEqual(self.issues(p, r, en), [])
        # Falsify back face only.
        src["faces"][1]["fields"]["oracle_text"] = "Draw ten cards at upkeep."
        rehash_source(src)
        rebind(p, en)
        self.assertTrue(any("SOURCE_FACTS_MISMATCH" in x
                            for x in self.issues(p, r, en)))


class TestF02InnerOuterId(PacketBase):
    def test_inner_id_replaced_rejected(self):
        p, r, en = copy.deepcopy((self.p, self.r, self.en))
        p["cards"][0]["facts"]["oracle_id"] = p["cards"][1]["oracle_id"]
        p["cards"][0]["oracle_digest"] = digest_obj(p["cards"][0]["facts"])
        r[0]["oracle_digest"] = p["cards"][0]["oracle_digest"]
        rebind(p, en)
        self.assertTrue(any("FACTS_ORACLE_ID_MISMATCH" in x
                            for x in self.issues(p, r, en)))

    def test_inner_id_missing_rejected(self):
        p, r, en = copy.deepcopy((self.p, self.r, self.en))
        del p["cards"][0]["facts"]["oracle_id"]
        p["cards"][0]["oracle_digest"] = digest_obj(p["cards"][0]["facts"])
        r[0]["oracle_digest"] = p["cards"][0]["oracle_digest"]
        rebind(p, en)
        self.assertTrue(any("FACTS_ORACLE_ID_MISMATCH" in x
                            for x in self.issues(p, r, en)))


class TestF03BlindAllowlist(PacketBase):
    def _leak(self, mutate):
        p, r, en = copy.deepcopy((self.p, self.r, self.en))
        mutate(p)
        p["cards"][0]["oracle_digest"] = digest_obj(p["cards"][0]["facts"])
        r[0]["oracle_digest"] = p["cards"][0]["oracle_digest"]
        rebind(p, en)
        return self.issues(p, r, en)

    def test_previous_score_rejected(self):
        errs = self._leak(lambda p: p["cards"][0]["facts"].update(
            previous_score=95))
        self.assertTrue(any("FORBIDDEN_BLIND_FIELD" in x or
                            "FACTS_FIELD_NOT_ALLOWED" in x for x in errs), errs)

    def test_renamed_leak_key_rejected_by_allowlist(self):
        errs = self._leak(lambda p: p["cards"][0]["facts"].update(
            prior_rating_value=95))
        self.assertTrue(any("FACTS_FIELD_NOT_ALLOWED" in x for x in errs), errs)

    def test_nested_price_in_faces_rejected(self):
        def mut(p):
            p["cards"][0]["facts"]["faces"] = [{
                "face_id": "front", "name": "Synthetic 0",
                "oracle_text": "Whenever you cast a creature spell, draw a card.",
                "price_usd": 12.5}]
        errs = self._leak(mut)
        self.assertTrue(errs)

    def test_score_field_in_source_rejected(self):
        p, r, en = copy.deepcopy((self.p, self.r, self.en))
        src = next(s for s in p["sources"] if s["source_id"] == "tam-card-0")
        src["faces"][0]["fields"]["previous_score"] = "95"
        rehash_source(src)
        rebind(p, en)
        errs = self.issues(p, r, en)
        self.assertTrue(any("SOURCE_FIELD_NOT_ALLOWED" in x or
                            "FORBIDDEN_BLIND_FIELD" in x for x in errs), errs)

    def test_objective_facts_accepted(self):
        def mut(p):
            p["cards"][0]["facts"].update(
                mana_cost="{2}{G}", type_line="Creature — Elf",
                colors=["G"], color_identity=["G"], mana_value=3,
                keywords=["reach"], legalities={"commander": "legal"})
            src = next(s for s in p["sources"]
                       if s["source_id"] == "tam-card-0")
            src["faces"][0]["fields"].update(
                mana_cost="{2}{G}", type_line="Creature — Elf")
            rehash_source(src)
        self.assertEqual(self._leak(mut), [])


class TestF04F05PacketHash(PacketBase):
    def test_missing_hash_rejected(self):
        en = dict(self.en); en.pop("packet_sha256")
        self.assertTrue(any("PACKET_SHA256_MISSING" in x
                            for x in self.issues(en=en)))

    def test_wrong_hash_rejected(self):
        en = dict(self.en, packet_sha256="0" * 64)
        self.assertTrue(any("PACKET_SHA256_MISMATCH" in x
                            for x in self.issues(en=en)))

    def test_bytes_hash_binding(self):
        raw = b'{"packet": "bytes"}'
        en = dict(self.en, packet_bytes_sha256=sha256_bytes(raw))
        self.assertEqual(self.issues(en=en, packet_bytes=raw), [])
        self.assertTrue(any("PACKET_BYTES_SHA256_MISMATCH" in x for x in
                            self.issues(en=en, packet_bytes=b"other")))
        self.assertTrue(any("PACKET_BYTES_NOT_SUPPLIED" in x
                            for x in self.issues(en=en)))
        self.assertTrue(any("PACKET_BYTES_SHA256_MISSING" in x for x in
                            self.issues(packet_bytes=raw)))


class TestF06StageSession(PacketBase):
    def test_wrong_stage_and_session_rejected(self):
        en = dict(self.en, stage="not_a_stage", session_key="foreign")
        errs = self.issues(en=en)
        self.assertTrue(any("ENVELOPE_SESSION_UNKNOWN" in x for x in errs), errs)

    def test_stage_mismatch_against_session_key_rejected(self):
        en = dict(self.en, stage="pilot")  # session_key says preflight
        self.assertTrue(any("ENVELOPE_SESSION_MISMATCH:stage" in x
                            for x in self.issues(en=en)))

    def test_slot_family_mismatch_rejected(self):
        en = dict(self.en, slot="B", family="OpenAI")
        errs = self.issues(en=en)
        self.assertTrue(any("ENVELOPE_SESSION_MISMATCH" in x for x in errs), errs)

    def test_tam_edges_session_does_not_exist(self):
        en = dict(self.en, kind="edges", session_key="tam-pilot-edges-A",
                  stage="pilot", packet_kind="edges")
        self.assertTrue(any("ENVELOPE_SESSION_UNKNOWN" in x
                            for x in self.issues(en=en)))

    def test_item_count_mismatch_rejected(self):
        # Pilot cards session expects 60 items, packet has 12.
        en = dict(self.en, stage="pilot", session_key="tam-pilot-cards-A")
        self.assertTrue(any("ENVELOPE_ITEM_COUNT" in x
                            for x in self.issues(en=en)))

    def test_extra_envelope_field_rejected(self):
        en = dict(self.en, previous_score=95)
        self.assertTrue(any("ENVELOPE_FIELD_NOT_ALLOWED" in x
                            for x in self.issues(en=en)))


class TestF07SessionPlanContent(unittest.TestCase):
    def test_valid_plan_and_hash(self):
        plan = f.session_plan()
        res = f.verify_session_plan(plan)
        self.assertEqual(res["total"], 57)
        self.assertEqual(res["content_sha256"],
                         f.session_plan_content_sha256(plan))
        self.assertEqual(len(res["content_sha256"]), 64)

    def test_falsified_kind_and_size_rejected(self):
        plan = f.session_plan(); plan[0]["kind"] = "pairs"; plan[0]["n_items"] = 0
        with self.assertRaises(ValueError):
            f.verify_session_plan(plan)

    def test_falsified_family_deps_flags_rejected(self):
        for field, value in [("family", "OpenAI"), ("depends_on", []),
                             ("fresh_session", False), ("slot", "B"),
                             ("packet_kind", "retest"), ("stage", "pilot")]:
            plan = f.session_plan(); plan[3][field] = value
            with self.assertRaises(ValueError, msg=field):
                f.verify_session_plan(plan)

    def test_duplicate_and_missing_rejected(self):
        plan = f.session_plan(); plan[1] = dict(plan[0])
        with self.assertRaises(ValueError):
            f.verify_session_plan(plan)
        with self.assertRaises(ValueError):
            f.verify_session_plan(f.session_plan()[:-1])

    def test_fires_under_python_O(self):
        root = pathlib.Path(__file__).resolve().parent.parent
        code = ("import freeze_pipeline as f; p=f.session_plan(); "
                "p[0]['n_items']=0; f.verify_session_plan(p)")
        env = dict(os.environ, PYTHONPATH=str(root))
        proc = subprocess.run([sys.executable, "-O", "-c", code],
                              capture_output=True, text=True, env=env)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("SESSION_PLAN_MISMATCH", proc.stderr)


class TestF08F09Ghol(unittest.TestCase):
    def _rows(self, ids):
        return [{"oracle_id": i, "holistic": 50, "primary_role": "advantage",
                 "reason": "Synthetic.", "confidence": "high",
                 "uncertainty": ""} for i in ids]

    def test_empty_rejected(self):
        self.assertTrue(f.validate_ghol_rows([], [], "tam"))
        ids = [str(uuid.UUID(int=9000 + i)) for i in range(6)]
        self.assertTrue(f.validate_ghol_rows([], ids, "tam"))
        self.assertTrue(f.validate_ghol_rows(self._rows(ids), [], "tam"))

    def test_expected_n_enforced(self):
        ids = [str(uuid.UUID(int=9000 + i)) for i in range(6)]
        self.assertEqual(f.validate_ghol_rows(self._rows(ids), ids, "tam",
                                              expected_n=6), [])
        self.assertTrue(f.validate_ghol_rows(self._rows(ids), ids, "tam",
                                             expected_n=24))

    def test_null_reason_uncertainty_fake_id_rejected(self):
        rows = [{"oracle_id": "fake", "holistic": None,
                 "primary_role": "advantage", "reason": None,
                 "confidence": "low", "uncertainty": None}]
        errs = f.validate_ghol_rows(rows, ["fake"], "tam")
        self.assertTrue(any("GHOL_ID_NOT_UUID" in x for x in errs), errs)
        self.assertTrue(any("GHOL_REASON_MISSING" in x for x in errs), errs)
        self.assertTrue(any("GHOL_UNCERTAINTY" in x for x in errs), errs)

    def test_null_holistic_with_reason_and_uncertainty_valid(self):
        ids = [str(uuid.UUID(int=9100))]
        rows = [{"oracle_id": ids[0], "holistic": None,
                 "primary_role": "advantage", "reason": "Facts incomplete.",
                 "confidence": "low", "uncertainty": "Missing ruling."}]
        self.assertEqual(f.validate_ghol_rows(rows, ids, "tam"), [])

    def test_duplicate_ids_rejected(self):
        ids = [str(uuid.UUID(int=9200 + i)) for i in range(2)]
        rows = self._rows(ids + ids[:1])
        self.assertTrue(f.validate_ghol_rows(rows, ids, "tam"))


class TestF10TasksAttestation(unittest.TestCase):
    def test_valid_with_external_hash(self):
        self.assertEqual(f.validate_tasks_key(
            f._synthetic_tasks(), expected_attestation_sha256=ATT), [])

    def test_unbound_attestation_fails_closed(self):
        errs = f.validate_tasks_key(f._synthetic_tasks())
        self.assertTrue(any("TASKS_ATTESTATION_UNBOUND" in x for x in errs))

    def test_invented_attestation_rejected(self):
        t = f._synthetic_tasks()
        t["attested_by"] = "invented"; t["attestation_sha256"] = "not-a-hash"
        t["decks"]["tam"]["preflight_mechanics"][0].update(
            expected={}, answer_spec={})
        t["decks"]["tam"]["preflight_pairs"][0]["a_side"] = {
            s: "garbage" for s in "ABC"}
        errs = f.validate_tasks_key(t, expected_attestation_sha256=ATT)
        self.assertTrue(any("ATTESTATION" in x for x in errs), errs)
        self.assertTrue(any("SPEC_EMPTY" in x or "EXPECTED_EMPTY" in x
                            for x in errs), errs)
        self.assertTrue(any("A_SIDE_INVALID" in x for x in errs), errs)

    def test_wrong_external_hash_and_bytes_rejected(self):
        t = f._synthetic_tasks()
        self.assertTrue(f.validate_tasks_key(
            t, expected_attestation_sha256="1" * 64))
        self.assertTrue(f.validate_tasks_key(
            t, expected_attestation_sha256=ATT, attestation_bytes=b"other"))
        self.assertEqual(f.validate_tasks_key(
            t, expected_attestation_sha256=ATT,
            attestation_bytes=b"attestation document (test fixture)"), [])

    def test_typed_expected_wrong_type_rejected(self):
        t = f._synthetic_tasks()
        t["decks"]["tam"]["preflight_mechanics"][0]["expected"] = {"ok": "yes"}
        errs = f.validate_tasks_key(t, expected_attestation_sha256=ATT)
        self.assertTrue(any("TASK_EXPECTED_TYPED" in x for x in errs), errs)

    def test_pair_side_mixed_and_dominance_type_rejected(self):
        t = f._synthetic_tasks()
        t["decks"]["tam"]["pilot_pairs"][0]["a_side"] = \
            {"A": "L", "B": "R", "C": "L"}
        t["decks"]["tam"]["pilot_pairs"][1]["strict_dominance"] = "yes"
        errs = f.validate_tasks_key(t, expected_attestation_sha256=ATT)
        self.assertTrue(any("A_SIDE_INVALID" in x for x in errs), errs)
        self.assertTrue(any("DOMINANCE_NOT_BOOL" in x for x in errs), errs)


class TestF11TaskDisjointness(unittest.TestCase):
    def test_duplicate_id_preflight_pilot_rejected(self):
        t = f._synthetic_tasks()
        t["decks"]["tam"]["pilot_mechanics"][0]["task_id"] = \
            t["decks"]["tam"]["preflight_mechanics"][0]["task_id"]
        errs = f.validate_tasks_key(t, expected_attestation_sha256=ATT)
        self.assertTrue(any("TASK_ID_DUPLICATE_GLOBAL" in x for x in errs))

    def test_duplicate_question_new_id_rejected(self):
        t = f._synthetic_tasks()
        t["decks"]["chulane"]["pilot_pairs"][0]["question"] = \
            t["decks"]["tam"]["preflight_pairs"][0]["question"]
        errs = f.validate_tasks_key(t, expected_attestation_sha256=ATT)
        self.assertTrue(any("TASK_QUESTION_DUPLICATE_GLOBAL" in x
                            for x in errs), errs)

    def test_duplicate_id_across_decks_rejected(self):
        t = f._synthetic_tasks()
        t["decks"]["chulane"]["preflight_mechanics"][0]["task_id"] = \
            t["decks"]["tam"]["preflight_mechanics"][0]["task_id"]
        errs = f.validate_tasks_key(t, expected_attestation_sha256=ATT)
        self.assertTrue(any("TASK_ID_DUPLICATE_GLOBAL" in x for x in errs))


def _registry_rows():
    rows = []
    for deck in f.DECKS:
        base = 200000 if deck == "tam" else 300000
        for si, stratum in enumerate(f.STRATA):
            for i in range(15):
                rows.append({"deck": deck,
                             "oracle_id": str(uuid.UUID(
                                 int=base + si * 100 + i)),
                             "stratum": stratum, "eligible": True,
                             "wave_exposed": True, "exclusion_reason": None})
    ledger = {d: [r["oracle_id"] for r in rows if r["deck"] == d]
              for d in f.DECKS}
    return rows, ledger


class TestF12Registry(unittest.TestCase):
    def test_valid_bound_registry(self):
        rows, ledger = _registry_rows()
        rec = f.registry_recount(rows, expected_ids_by_deck=ledger)
        self.assertEqual(rec["errors"], [])
        self.assertTrue(all(rec["decks"][d]["stratum_minimum_15_met"]
                            for d in f.DECKS))

    def test_audit_probe_rejected(self):
        reg = [{"deck": d, "oracle_id": "invalid-repeated-id", "stratum": s,
                "eligible": "false", "wave_exposed": "false",
                "exclusion_reason": None, "previous_score": 99}
               for d in f.DECKS for s in f.STRATA for _ in range(15)]
        rec = f.registry_recount(reg)
        self.assertTrue(rec["errors"])
        self.assertFalse(any(rec["decks"][d]["stratum_minimum_15_met"]
                             for d in f.DECKS))

    def test_unbound_ledger_fails_closed(self):
        rows, _ = _registry_rows()
        rec = f.registry_recount(rows)
        self.assertTrue(any("REGISTRY_LEDGER_UNBOUND" in x
                            for x in rec["errors"]))
        self.assertFalse(rec["decks"]["tam"]["stratum_minimum_15_met"])

    def test_ledger_mismatch_rejected(self):
        rows, ledger = _registry_rows()
        ledger["tam"] = ledger["tam"][:-1] + [str(uuid.UUID(int=999999))]
        rec = f.registry_recount(rows, expected_ids_by_deck=ledger)
        self.assertTrue(any("REGISTRY_LEDGER_MISMATCH" in x
                            for x in rec["errors"]))

    def test_duplicate_string_bool_hidden_score_rejected(self):
        rows, ledger = _registry_rows()
        rows.append(dict(rows[0]))  # duplicate within deck
        rec = f.registry_recount(rows, expected_ids_by_deck=ledger)
        self.assertTrue(any("REGISTRY_DUPLICATE_ID" in x
                            for x in rec["errors"]))
        rows, ledger = _registry_rows()
        rows[0]["eligible"] = "true"
        rec = f.registry_recount(rows, expected_ids_by_deck=ledger)
        self.assertTrue(any("REGISTRY_FLAG_NOT_BOOL" in x
                            for x in rec["errors"]))
        rows, ledger = _registry_rows()
        rows[0]["previous_score"] = 99
        rec = f.registry_recount(rows, expected_ids_by_deck=ledger)
        self.assertTrue(any("REGISTRY_FIELDS" in x for x in rec["errors"]))

    def test_exclusion_consistency(self):
        rows, ledger = _registry_rows()
        rows[0]["exclusion_reason"] = "FORMAT_BANNED"  # but eligible
        rec = f.registry_recount(rows, expected_ids_by_deck=ledger)
        self.assertTrue(any("ELIGIBLE_WITH_REASON" in x
                            for x in rec["errors"]))
        rows, ledger = _registry_rows()
        rows[0]["eligible"] = False  # no reason
        rec = f.registry_recount(rows, expected_ids_by_deck=ledger)
        self.assertTrue(any("INELIGIBLE_WITHOUT_REASON" in x
                            for x in rec["errors"]))


class TestF13F14Families(unittest.TestCase):
    def test_invented_families_count_zero(self):
        self.assertEqual(f.family_count(
            [("invented-family-a", "unrecognized"),
             ("invented-family-b", "unrecognized")]), 0)
        self.assertIsNone(e.normalize_family("Acme AI", "Acme-1"))

    def test_conflicting_provider_model_rejected(self):
        self.assertIsNone(e.normalize_family("OpenAI", "Claude X"))
        self.assertIsNone(e.normalize_family("Anthropic", "GPT-5"))
        self.assertIsNone(e.normalize_family("Google", "ChatGPT"))
        self.assertEqual(f.family_count([("OpenAI", "Claude X")]), 0)

    def test_registry_aliases_one_family(self):
        self.assertEqual(e.normalize_family("Anthropic", "Claude X"),
                         "anthropic")
        self.assertEqual(e.normalize_family("Claude", ""), "anthropic")
        self.assertEqual(e.normalize_family("ChatGPT", ""), "openai")
        self.assertEqual(f.family_count(
            [("Anthropic", "Claude X"), ("Claude", "Claude Y")]), 1)
        self.assertEqual(f.family_count(
            [("Anthropic", "Claude"), ("OpenAI", "GPT"),
             ("Google", "Gemini")]), 3)

    def test_unknown_never_counts(self):
        self.assertIsNone(e.normalize_family("unknown", "Claude X"))
        self.assertEqual(f.family_count([("unknown", "Mystery")]), 0)


if __name__ == "__main__":
    unittest.main()
