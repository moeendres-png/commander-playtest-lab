"""Synthetic session chronology and judgment classification regressions."""

import json
import sys
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from evaluate_v2 import evaluate_run, successor_semantic_label  # noqa: E402
from fixtures_stage import build_run, refresh, write_json  # noqa: E402
from freeze_successor import COMPONENTS, build_successor  # noqa: E402
from freeze_unified import sha256_bytes  # noqa: E402
from pilot_schedule import plan_sessions, verify_schedule  # noqa: E402


class TestSchedule(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads((ROOT / "contract/session-plan.json").read_bytes())
        self.rows = plan_sessions(self.plan)
        self.start = datetime(2026, 12, 12, tzinfo=UTC)
        self.ledger = [self.observation(key, row) for key, row in self.rows.items()]

    def observation(self, key, row):
        day = 0 if row["stage"] == "preflight" else 2
        offset = {"ghol": 6, "retest": 31}.get(row["kind"], 0)
        start = self.start + timedelta(days=day, hours=offset)
        return {
            "session_key": key,
            "session_id": "record-" + key,
            "slot": row["slot"],
            "verified_model_family": {"A": "same", "B": "same", "C": "other"}[row["slot"]],
            "packet_sha256": sha256(f"packet:{key}".encode()).hexdigest(),
            "response_sha256": sha256(f"response:{key}".encode()).hexdigest(),
            "started_utc": start.isoformat().replace("+00:00", "Z"),
            "ended_utc": (start + timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
        }

    def item(self, key):
        return next(row for row in self.ledger if row["session_key"] == key)

    def test_exact_57_and_24_hours_two_actual_families(self):
        result = verify_schedule(self.plan, self.ledger, "pilot")
        self.assertEqual(result["observed"], 57)
        self.assertEqual(result["by_slot"], {"A": 19, "B": 19, "C": 19})
        self.assertEqual(result["verified_model_family_count"], 2)
        self.assertEqual(result["issues"], [])

    def test_retest_does_not_ignore_other_deck_holistic_end(self):
        row = self.item("chulane-pilot-ghol-A")
        row["ended_utc"] = "2026-12-14T07:00:01Z"
        result = verify_schedule(self.plan, self.ledger, "pilot")
        self.assertIn("RETEST_BEFORE_24H_LOCK:A", result["issues"])

    def test_separate_holistic_session_waits_for_other_deck_main(self):
        self.item("chulane-preflight-mechanics-B")["ended_utc"] = "2026-12-12T06:00:01Z"
        result = verify_schedule(self.plan, self.ledger, "pilot")
        self.assertIn("GHOL_BEFORE_MAIN_LOCK:preflight:B", result["issues"])

    def test_unreported_session_does_not_count_as_complete(self):
        self.ledger.pop()
        result = verify_schedule(self.plan, self.ledger, "pilot")
        self.assertIn("SESSION_LEDGER_INCOMPLETE", result["issues"])
        self.assertEqual((result["observed"], len(result["missing"])), (56, 1))

    def test_score_question_does_not_become_a_mechanical_failure(self):
        claim = {
            "rule_mechanics": "CORRECT",
            "reason_verdict": "PASS",
            "score_plausibility": "QUESTION_UNPROVEN",
        }
        self.assertEqual(successor_semantic_label(claim), "PASS")
        claim["rule_mechanics"] = "FALSE"
        self.assertEqual(successor_semantic_label(claim), "FAIL")


class TestSuccessorEvaluation(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        for role, (relative, _) in COMPONENTS.items():
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            raw = (
                b"synthetic reference component"
                if role == "evidence_tasks"
                else (ROOT / relative).read_bytes()
            )
            target.write_bytes(raw)
        self.freeze = self.root / "freeze-manifest.successor.json"
        write_json(self.freeze, build_successor(self.root))
        self.freeze_pin = sha256_bytes(self.freeze.read_bytes())
        contract = json.loads((self.root / COMPONENTS["contract"][0]).read_bytes())
        with patch("fixtures_stage.MODEL_IDS", contract["model_ids"]):
            self.run_dir = build_run(self.root, "preflight")
        run = json.loads((self.run_dir / "run.json").read_bytes())
        self.sessions = []
        for deck, details in run["decks"].items():
            for rater in details["raters"]:
                path = self.run_dir / rater["semantic_audit"]["file"]
                audit = json.loads(path.read_bytes())
                for claims in audit["labels"].values():
                    for ident in claims:
                        claims[ident] = {
                            "rule_mechanics": "CORRECT",
                            "reason_verdict": "PASS",
                            "score_plausibility": "NOT_ASSESSED",
                        }
                write_json(path, audit)
                slot = rater["slot"]
                for kind, output in rater["outputs"].items():
                    self.sessions.append(
                        {
                            "session_key": f"{deck}-preflight-{kind}-{slot}",
                            "session_id": output["session_id"],
                            "slot": slot,
                            "verified_model_family": {"A": "same", "B": "same", "C": "other"}[slot],
                            "packet_sha256": output["packet_sha256"],
                            "response_sha256": output["sha256"],
                            "started_utc": output["started_utc"],
                            "ended_utc": output["ended_utc"],
                        }
                    )
        run = refresh(self.run_dir)
        self.ledger = self.root / "ledger.json"
        self.record = {
            "schema": "V2_AUTHENTICATED_SESSION_LEDGER_V1",
            "freeze_manifest_sha256": self.freeze_pin,
            "reference_key_sha256": run["key"]["sha256"],
            "sessions": self.sessions,
        }

    def evaluate(self):
        write_json(self.ledger, self.record)
        return evaluate_run(
            self.run_dir,
            self.root,
            self.freeze_pin,
            self.freeze,
            session_ledger=self.ledger,
            expected_session_ledger_sha256=sha256_bytes(self.ledger.read_bytes()),
        )

    def test_synthetic_successor_preflight_passes_only_diagnostic_gates(self):
        result = self.evaluate()
        self.assertTrue(result["gate_pass"], result["issues"])
        self.assertEqual(result["session_schedule"]["observed"], 24)
        self.assertEqual(result["session_schedule"]["verified_model_family_count"], 2)
        self.assertEqual(result["release"], "BLOCKED_MANUAL_RELEASE_REVIEW")

    def test_resealed_unattested_reference_key_is_rejected(self):
        self.record["reference_key_sha256"] = "1" * 64
        result = self.evaluate()
        self.assertFalse(result["gate_pass"])
        self.assertIn("SUCCESSOR_SESSION_AUTHORITY_UNVERIFIED", result["issues"])

    def test_output_must_match_external_session_record(self):
        self.sessions[0]["response_sha256"] = "1" * 64
        result = self.evaluate()
        self.assertFalse(result["gate_pass"])
        self.assertTrue(
            any(issue.startswith("SESSION_AUTHORITY_MISMATCH:") for issue in result["issues"])
        )
