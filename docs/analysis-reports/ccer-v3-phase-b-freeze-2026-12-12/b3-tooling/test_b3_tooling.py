#!/usr/bin/env python3
"""Tests for B3 sampler/power tooling.  Synthetic data only.

Every failure class has a known-positive test (a case that must
raise HoldError), not only happy paths.
Run: python3 -m unittest test_b3_tooling -v   (in this directory)
"""

from __future__ import annotations

import copy
import hashlib
import unittest

import power
import sampler
from sampler import HoldError


def run_synthetic(
    seed: bytes = b"synthetic-test-seed-0123456789", config_mut=None, frame_mut=None
):
    frame_raw = sampler.synthetic_frame()
    if frame_mut:
        frame_mut(frame_raw)
    frame = sampler.parse_frame(frame_raw)
    keys = [c.key for c in frame.contexts]
    config_raw = sampler.default_config(keys)
    if config_mut:
        config_mut(config_raw)
    return sampler.Sampler(frame, sampler.parse_config(config_raw), seed)


class TestSyntheticDraw(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = run_synthetic().run()

    def test_frame_sizes_and_overlap_815(self):
        ov = self.result["overlap"]
        self.assertEqual(sorted(ov["frame_n"].values()), [1649, 6329])
        self.assertEqual(list(ov["pairwise_overlap"].values()), [815])
        self.assertEqual(ov["union_n"], 7163)  # 1649 + 6329 - 815

    def test_stage_sizes_pairs_retest(self):
        for ctx in self.result["contexts"].values():
            self.assertEqual(
                {s: v["n"] for s, v in ctx["stages"].items()}, sampler.STAGE_SIZES
            )
            self.assertEqual(len(ctx["pairs"]), 60)
            self.assertEqual(len(ctx["retest"]), 12)
            calib = {
                oid
                for cell in ctx["stages"]["calibration"]["cells"].values()
                for oid in cell["drawn"]
            }
            self.assertTrue(set(ctx["retest"]) <= calib)
            holdout = {oid for cell in ctx["stages"]["holdout"]["cells"].values()
                       for oid in cell["drawn"]}
            flat = [oid for pair in ctx["pairs"] for oid in pair]
            self.assertEqual(sorted(flat), sorted(holdout))  # B1 v3 W10

    def test_global_disjointness_incl_overlap_pool(self):
        drawn = [
            oid
            for ctx in self.result["contexts"].values()
            for stage in ctx["stages"].values()
            for cell in stage["cells"].values()
            for oid in cell["drawn"]
        ]
        self.assertEqual(len(drawn), 624)  # 312 x 2
        self.assertEqual(len(set(drawn)), 624)  # no oracle_id twice
        self.assertEqual(self.result["drawn_distinct_oracle_ids"], 624)

    def test_holdout_delta_totals_exact(self):
        for ctx in self.result["contexts"].values():
            totals = {d: 0 for d in sampler.DELTA_CLASSES}
            for cell_id, cell in ctx["stages"]["holdout"]["cells"].items():
                totals[cell_id.split("|")[1]] += len(cell["drawn"])
            self.assertEqual(
                totals,
                {
                    "DELTA_UNKNOWN": 30,
                    "DELTA_ZERO": 42,
                    "DELTA_POS": 24,
                    "DELTA_NEG": 24,
                },
            )

    def test_replacement_lists_disjoint_from_everything_drawn(self):
        drawn = {
            oid
            for ctx in self.result["contexts"].values()
            for stage in ctx["stages"].values()
            for cell in stage["cells"].values()
            for oid in cell["drawn"]
        }
        for ctx in self.result["contexts"].values():
            for stage in ctx["stages"].values():
                for cell in stage["cells"].values():
                    self.assertFalse(set(cell["replacements"]) & drawn)
                    self.assertEqual(
                        len(cell["replacements"]), len(set(cell["replacements"]))
                    )

    def test_inclusion_probabilities_and_delta_calibration(self):
        for ctx in self.result["contexts"].values():
            for stage in ctx["stages"].values():
                for cell in stage["cells"].values():
                    self.assertGreaterEqual(cell["available_n"], cell["quota"])
                    self.assertAlmostEqual(
                        cell["inclusion_probability"],
                        cell["quota"] / cell["available_n"],
                    )
                    self.assertGreater(cell["inclusion_probability"], 0)
                    self.assertLessEqual(cell["inclusion_probability"], 1)
                for flag, need in stage["flag_minimums"].items():
                    self.assertGreaterEqual(stage["flag_counts"][flag], need)
            calib = ctx["calibration_delta_class_counts"]
            self.assertEqual(set(calib), set(sampler.DELTA_CLASSES))
            self.assertEqual(sum(calib.values()), 120)
            self.assertEqual(
                sum(ctx["frame_delta_class_counts"].values()),
                self.result["overlap"]["frame_n"][
                    next(k for k, v in self.result["contexts"].items() if v is ctx)
                ],
            )

    def test_frame_hash_context_and_card_order_independent(self):
        frame_raw = sampler.synthetic_frame()
        reference = sampler.parse_frame(copy.deepcopy(frame_raw)).frame_hash
        frame_raw["contexts"].reverse()
        for entry in frame_raw["contexts"]:
            entry["cards"].reverse()
        self.assertEqual(sampler.parse_frame(frame_raw).frame_hash, reference)

    def test_context_and_card_swap_same_result_hash(self):
        # Frame listing order is not a draw input: with the config
        # (incl. context_order) and seed held fixed, swapping the
        # context order and reversing every card list must reproduce
        # the sealed result bit-identically, result_hash included.
        # Regression: overlap_report built the pair key in listing
        # order ("TAM ∩ Chulane" vs "Chulane ∩ TAM"), so the swap
        # changed result_hash although frame_hash was stable.
        frame_raw = sampler.synthetic_frame()
        keys = [
            sampler.parse_context(entry["context"]).key
            for entry in frame_raw["contexts"]
        ]
        frame_raw["contexts"].reverse()
        for entry in frame_raw["contexts"]:
            entry["cards"].reverse()
        config = sampler.parse_config(sampler.default_config(keys))
        swapped = sampler.Sampler(
            sampler.parse_frame(frame_raw),
            config,
            b"synthetic-test-seed-0123456789",
        ).run()
        self.assertEqual(
            list(swapped["overlap"]["pairwise_overlap"]),
            [" ∩ ".join(sorted(keys))],
        )
        self.assertEqual(swapped["overlap"], self.result["overlap"])
        self.assertEqual(swapped["result_hash"], self.result["result_hash"])
        self.assertEqual(swapped, self.result)

    def test_reproducible_bit_identical(self):
        again = run_synthetic().run()
        self.assertEqual(again["result_hash"], self.result["result_hash"])

    def test_seed_change_changes_draw(self):
        other = run_synthetic(
            config_mut=lambda c: c["flag_minimums"]["holdout"].update(weak=19)
        ).run()
        self.assertNotEqual(other["result_hash"], self.result["result_hash"])

    def test_frame_change_changes_hash(self):
        def mutate(frame_raw):
            frame_raw["contexts"][0]["cards"][0]["primary_role"] = "other"

        changed = run_synthetic(frame_mut=mutate)
        self.assertNotEqual(changed.frame.frame_hash, self.result["frame_hash"])


class TestFailClosed(unittest.TestCase):
    def test_duplicate_oracle_id_in_context(self):
        def mutate(frame_raw):
            frame_raw["contexts"][0]["cards"][1]["oracle_id"] = frame_raw["contexts"][
                0
            ]["cards"][0]["oracle_id"]

        with self.assertRaises(HoldError):
            run_synthetic(frame_mut=mutate)

    def test_sampler_never_sees_delta_value(self):
        def mutate(frame_raw):
            frame_raw["contexts"][0]["cards"][0]["delta"] = 1.5

        with self.assertRaises(HoldError):
            run_synthetic(frame_mut=mutate)

    def test_missing_delta_class_is_error_not_unknown(self):
        def mutate(frame_raw):
            frame_raw["contexts"][0]["cards"][0]["delta_class"] = None

        with self.assertRaises(HoldError):
            run_synthetic(frame_mut=mutate)

    def test_unknown_role(self):
        def mutate(frame_raw):
            frame_raw["contexts"][0]["cards"][0]["primary_role"] = "combo"

        with self.assertRaises(HoldError):
            run_synthetic(frame_mut=mutate)

    def test_pod_size_outside_4_to_8(self):
        def mutate(frame_raw):
            frame_raw["contexts"][0]["context"]["pod_size"] = 3

        with self.assertRaises(HoldError):
            run_synthetic(frame_mut=mutate)

    def test_stage_size_change_rejected(self):
        def mutate(cfg):
            cfg["stage_sizes"] = {
                "rule": 24,
                "method": 48,
                "calibration": 120,
                "holdout": 48,
            }

        with self.assertRaises(HoldError):
            run_synthetic(config_mut=mutate)

    def test_retest_below_12_rejected(self):
        with self.assertRaises(HoldError):
            run_synthetic(config_mut=lambda c: c.update(retest_n=11))

    def test_delta_totals_must_sum_120(self):
        def mutate(cfg):
            cfg["holdout_delta_totals"]["DELTA_POS"] = 23

        with self.assertRaises(HoldError):
            run_synthetic(config_mut=mutate)

    def test_infeasible_delta_quota_holds_no_filling(self):
        # Demand 120 DELTA_POS in TAM: synthetic TAM cannot offer that
        # after exclusions; must HOLD, never fill from another class.
        def mutate(cfg):
            cfg["holdout_delta_totals"] = {
                "DELTA_UNKNOWN": 0,
                "DELTA_ZERO": 0,
                "DELTA_POS": 120,
                "DELTA_NEG": 0,
            }

        with self.assertRaises(HoldError):
            run_synthetic(config_mut=mutate).run()

    def test_infeasible_flag_quota_holds(self):
        def mutate(cfg):
            cfg["flag_minimums"]["rule"]["weak"] = 24
            cfg["flag_minimums"]["rule"]["new"] = 24
            cfg["flag_minimums"]["rule"]["rare_mechanic"] = 24

        with self.assertRaises(HoldError):
            run_synthetic(config_mut=mutate).run()

    def test_burned_ids_never_drawn(self):
        frame_raw = sampler.synthetic_frame()
        burned = [c["oracle_id"] for c in frame_raw["contexts"][0]["cards"][:50]]
        result = run_synthetic(
            config_mut=lambda c: c.update(burned_oracle_ids=burned)
        ).run()
        drawn = {
            oid
            for ctx in result["contexts"].values()
            for stage in ctx["stages"].values()
            for cell in stage["cells"].values()
            for oid in cell["drawn"]
        }
        self.assertFalse(drawn & set(burned))

    def test_strict_context_types_and_allowlist(self):
        def pod_str(frame_raw):
            frame_raw["contexts"][0]["context"]["pod_size"] = "6"

        def extra_field(frame_raw):
            frame_raw["contexts"][0]["context"]["owner"] = "x"

        def flag_int(frame_raw):
            frame_raw["contexts"][0]["cards"][0]["flags"]["weak"] = 1

        def flag_missing(frame_raw):
            del frame_raw["contexts"][0]["cards"][0]["flags"]["rare_mechanic"]

        for mutate in (pod_str, extra_field, flag_int, flag_missing):
            with self.assertRaises(HoldError):
                run_synthetic(frame_mut=mutate)

    def test_digest_mismatch_across_contexts_holds(self):
        def mutate(frame_raw):
            # First card is a shared overlap id in both contexts.
            frame_raw["contexts"][1]["cards"][0]["card_digest"] = hashlib.sha256(
                b"different"
            ).hexdigest()

        with self.assertRaises(HoldError):
            run_synthetic(frame_mut=mutate)

    def test_strict_config_types_allowlist_contract_hash(self):
        mutations = [
            lambda c: c.update(contract_hash=""),
            lambda c: c.update(contract_hash=None),
            lambda c: c.update(retest_n="12"),
            lambda c: c.update(retest_n=12.0),
            lambda c: c.update(retest_n=True),
            lambda c: c.update(unknown_field=1),
            lambda c: c["flag_minimums"]["rule"].pop("weak"),
            lambda c: c["role_minimums"].update(rule=5),  # 6*5 > 24
            lambda c: c.update(burned_oracle_ids=["X", "X"]),
            lambda c: c.update(context_order=["A", "A"]),
        ]
        for mutate in mutations:
            with self.assertRaises(HoldError):
                run_synthetic(config_mut=mutate)

    def test_run_reentry_holds(self):
        sampler_obj = run_synthetic()
        sampler_obj.run()
        with self.assertRaises(HoldError):
            sampler_obj.run()

    def test_short_secret_rejected(self):
        with self.assertRaises(HoldError):
            run_synthetic(seed=b"short")


class TestAllocation(unittest.TestCase):
    def test_exact_sum_minimums_caps(self):
        alloc = sampler.allocate(
            60,
            {"a": 100, "b": 10, "c": 1},
            {"a": 8, "b": 8, "c": 0},
            {"a": 100, "b": 10, "c": 1},
        )
        self.assertEqual(sum(alloc.values()), 60)
        self.assertGreaterEqual(alloc["b"], 8)
        self.assertLessEqual(alloc["c"], 1)
        # Caps sum 111 < 120: infeasible, must raise (known-positive).
        with self.assertRaises(HoldError):
            sampler.allocate(
                120,
                {"a": 100, "b": 10, "c": 1},
                {"a": 8, "b": 8, "c": 8},
                {"a": 100, "b": 10, "c": 1},
            )

    def test_infeasible_caps_raise(self):
        with self.assertRaises(HoldError):
            sampler.allocate(120, {"a": 5}, {}, {"a": 5})

    def test_minimum_above_cap_raises_not_capped(self):
        with self.assertRaises(HoldError):
            sampler.allocate(10, {"a": 50, "b": 50}, {"a": 9}, {"a": 5, "b": 50})

    def test_minimums_over_n_raise(self):
        with self.assertRaises(HoldError):
            sampler.allocate(
                10, {"a": 50, "b": 50}, {"a": 8, "b": 8}, {"a": 50, "b": 50}
            )

    def test_deterministic_tie_break(self):
        a = sampler.allocate(
            10, {"b": 10, "a": 10, "c": 10}, {}, {"a": 10, "b": 10, "c": 10}
        )
        b = sampler.allocate(
            10, {"c": 10, "a": 10, "b": 10}, {}, {"a": 10, "b": 10, "c": 10}
        )
        self.assertEqual(a, b)
        self.assertEqual(sum(a.values()), 10)


class TestReplacement(unittest.TestCase):
    def setUp(self):
        self.sampler = run_synthetic()
        self.result = self.sampler.run()
        self.key = next(iter(self.result["contexts"]))

    def _first_id(self, stage):
        cells = self.result["contexts"][self.key]["stages"][stage]["cells"]
        return next(iter(cells.values()))["drawn"][0]

    def _replace(self, stage, out_id, **kw):
        kw.setdefault("ratings_started", False)
        kw.setdefault("reason_code", "frame_error")
        return sampler.apply_replacement(
            self.result,
            self.key,
            stage,
            out_id,
            frame=self.sampler.frame,
            config=self.sampler.config,
            **kw,
        )

    def test_replacement_same_cell_before_ratings(self):
        out_id = self._first_id("method")
        old_result_hash = self.result["result_hash"]
        entry = self._replace("method", out_id)
        self.assertNotEqual(entry["in"], out_id)
        drawn = {
            oid
            for ctx in self.result["contexts"].values()
            for stage in ctx["stages"].values()
            for cell in stage["cells"].values()
            for oid in cell["drawn"]
        }
        self.assertNotIn(out_id, drawn)
        self.assertEqual(len(drawn), 624)
        # Protocol old/new for every hash; result_hash recomputed and
        # verifiable, pairs/retest provably unchanged.
        self.assertEqual(entry["old_result_hash"], old_result_hash)
        self.assertEqual(entry["new_result_hash"], self.result["result_hash"])
        self.assertNotEqual(entry["old_result_hash"], entry["new_result_hash"])
        self.assertNotEqual(entry["old_list_hash"], entry["new_list_hash"])
        self.assertEqual(entry["old_pairs_hash"], entry["new_pairs_hash"])
        self.assertEqual(entry["old_retest_hash"], entry["new_retest_hash"])
        self.assertEqual(sampler._result_hash(self.result), self.result["result_hash"])
        self.assertEqual(self.result["replacement_log"], [entry])
        for flag, need in entry["flag_minimums"].items():
            self.assertGreaterEqual(entry["flag_counts_after"][flag], need)

    def test_replacement_after_ratings_started_holds(self):
        with self.assertRaises(HoldError):
            self._replace("holdout", self._first_id("holdout"), ratings_started=True)

    def test_replacement_without_reason_holds(self):
        with self.assertRaises(HoldError):
            self._replace("holdout", self._first_id("holdout"), reason_code="")

    def test_calibration_replacement_forbidden_holds_unmutated(self):
        before = copy.deepcopy(self.result)
        with self.assertRaises(HoldError):
            self._replace("calibration", self._first_id("calibration"))
        self.assertEqual(self.result, before)

    def test_replacement_frame_config_mismatch_holds(self):
        other = run_synthetic(
            config_mut=lambda c: c["flag_minimums"]["holdout"].update(weak=19)
        )
        with self.assertRaises(HoldError):
            sampler.apply_replacement(
                self.result,
                self.key,
                "holdout",
                self._first_id("holdout"),
                ratings_started=False,
                reason_code="frame_error",
                frame=other.frame,
                config=other.config,
            )

    def _handbuilt(self, replacements, burned=()):
        """Minimal sealed result: one weak holdout card, flag minimum
        weak>=1, so a non-weak replacement breaks the quota."""
        ctx_raw = {
            "commander": "TAM",
            "bracket": "B3",
            "pod_size": 6,
            "strategy_id": "synthetic",
            "strategy_version": "0",
            "snapshot_id": "synthetic",
        }
        key = sampler.parse_context(ctx_raw).key

        def card(oid, weak):
            return {
                "oracle_id": oid,
                "card_digest": hashlib.sha256(oid.encode()).hexdigest(),
                "primary_role": "lands",
                "flags": {"weak": weak, "new": False, "rare_mechanic": False},
                "delta_class": "DELTA_ZERO",
            }

        frame = sampler.parse_frame(
            {
                "contexts": [
                    {
                        "context": ctx_raw,
                        "cards": [
                            card("OUT", True),
                            card("CAND-NONWEAK", False),
                            card("CAND-WEAK", True),
                            card("CAND-BURNED", True),
                        ],
                    }
                ]
            }
        )
        config_raw = sampler.default_config([key])
        config_raw["flag_minimums"]["method"] = {
            "weak": 1,
            "new": 0,
            "rare_mechanic": 0,
        }
        config_raw["burned_oracle_ids"] = list(burned)
        config = sampler.parse_config(config_raw)
        cells = {
            "lands": {
                "quota": 1,
                "available_n": 4,
                "inclusion_probability": 1 / 4,
                "drawn": ["OUT"],
                "replacements": replacements,
            }
        }
        result = {
            "frame_hash": frame.frame_hash,
            "config_hash": config.config_hash,
            "contract_hash": config.contract_hash,
            "contexts": {
                key: {
                    "stages": {
                        "method": {
                            "n": 1,
                            "list_hash": sampler._stage_list_hash(
                                key, "method", cells
                            ),
                            "cells": cells,
                            "flag_counts": {
                                "weak": 1,
                                "new": 0,
                                "rare_mechanic": 0,
                            },
                        }
                    },
                    "pairs": [],
                    "pairs_hash": sampler.hash_obj({"context": key, "pairs": []}),
                    "retest": [],
                    "retest_hash": sampler.hash_obj({"context": key, "retest": []}),
                }
            },
            "replacement_log": [],
        }
        result["result_hash"] = sampler._result_hash(result)
        return result, key, frame, config

    def test_flag_quota_breach_holds_unmutated(self):
        result, key, frame, config = self._handbuilt(["CAND-NONWEAK"])
        before = copy.deepcopy(result)
        with self.assertRaises(HoldError):
            sampler.apply_replacement(
                result,
                key,
                "method",
                "OUT",
                ratings_started=False,
                reason_code="frame_error",
                frame=frame,
                config=config,
            )
        self.assertEqual(result, before)

    def test_flag_quota_skips_to_preserving_candidate(self):
        result, key, frame, config = self._handbuilt(["CAND-NONWEAK", "CAND-WEAK"])
        entry = sampler.apply_replacement(
            result,
            key,
            "method",
            "OUT",
            ratings_started=False,
            reason_code="frame_error",
            frame=frame,
            config=config,
        )
        self.assertEqual(entry["in"], "CAND-WEAK")
        self.assertEqual(entry["skipped_flag_quota"], ["CAND-NONWEAK"])
        self.assertEqual(entry["flag_counts_after"]["weak"], 1)
        self.assertNotEqual(entry["old_result_hash"], entry["new_result_hash"])

    def test_burned_candidate_skipped_to_valid_candidate(self):
        # CAND-BURNED is weak, so the flag quota alone would accept
        # it; only the burned check keeps it out.  It is skipped and
        # named in the protocol, like drawn/quota skips.
        result, key, frame, config = self._handbuilt(
            ["CAND-BURNED", "CAND-WEAK"], burned=["CAND-BURNED"]
        )
        entry = sampler.apply_replacement(
            result,
            key,
            "method",
            "OUT",
            ratings_started=False,
            reason_code="frame_error",
            frame=frame,
            config=config,
        )
        self.assertEqual(entry["in"], "CAND-WEAK")
        self.assertEqual(entry["skipped_burned"], ["CAND-BURNED"])

    def test_only_burned_candidate_holds_unmutated(self):
        result, key, frame, config = self._handbuilt(
            ["CAND-BURNED"], burned=["CAND-BURNED"]
        )
        before = copy.deepcopy(result)
        with self.assertRaises(HoldError):
            sampler.apply_replacement(
                result,
                key,
                "method",
                "OUT",
                ratings_started=False,
                reason_code="frame_error",
                frame=frame,
                config=config,
            )
        self.assertEqual(result, before)


class TestBlinding(unittest.TestCase):
    def _package(self):
        return {
            "item_id": "0123456789abcdef",
            "commander": "TAM",
            "bracket": "B3",
            "pod_size": 6,
            "strategy": "synthetic",
            "card_name": "Synthetic Card",
            "mana_cost": "{2}{G}",
            "type_line": "Creature",
            "oracle_text": "Draw a card.",
            "power_toughness": "2/2",
            "rubric": "K1..K4 anchors",
            "form": {"k1": None, "holistic": None},
        }

    def test_clean_package_passes(self):
        sampler.validate_package(self._package())

    def test_extra_field_holds(self):
        pkg = self._package()
        pkg["usage_rate"] = 0.42
        with self.assertRaises(HoldError):
            sampler.validate_package(pkg)

    def test_missing_required_field_holds(self):
        for field_name in (
            "bracket",
            "strategy",
            "mana_cost",
            "type_line",
            "power_toughness",
        ):
            pkg = self._package()
            del pkg[field_name]
            with self.assertRaises(HoldError):
                sampler.validate_package(pkg)

    def test_item_id_must_be_pseudonymous_not_oracle_id(self):
        for bad in (
            "SYN-TAM-00100",
            "123e4567-e89b-12d3-a456-426614174000",
            "abc123",
            42,
        ):
            pkg = self._package()
            pkg["item_id"] = bad
            with self.assertRaises(HoldError):
                sampler.validate_package(pkg)

    def test_prefilled_or_unknown_form_holds(self):
        pkg = self._package()
        pkg["form"] = {"k1": 80, "holistic": None}
        with self.assertRaises(HoldError):
            sampler.validate_package(pkg)
        pkg = self._package()
        pkg["form"] = {"k1": None, "usage_note": None}
        with self.assertRaises(HoldError):
            sampler.validate_package(pkg)

    def test_deny_token_in_structural_field_holds(self):
        pkg = self._package()
        pkg["rubric"] = "compare against the holdout reference"
        with self.assertRaises(HoldError):
            sampler.validate_package(pkg)
        pkg = self._package()
        pkg["rubric"] = "weight by inclusion probability"
        with self.assertRaises(HoldError):
            sampler.validate_package(pkg)

    def test_item_ids_pseudonymous_and_stage_specific(self):
        s = run_synthetic()
        ctx = s.frame.contexts[0]
        a = s.item_id(ctx, "calibration", "SYN-TAM-00100")
        b = s.item_id(ctx, "retest", "SYN-TAM-00100")
        self.assertNotEqual(a, b)  # retest not recognisable by id
        self.assertNotIn("SYN", a)

    def test_rater_orders_differ_and_are_permutations(self):
        s = run_synthetic()
        ctx = s.frame.contexts[0]
        ids = [f"SYN-TAM-{i:05d}" for i in range(900, 960)]
        o1 = s.rater_order(ctx, "calibration", ids, "R1")
        o2 = s.rater_order(ctx, "calibration", ids, "R2")
        self.assertEqual(sorted(o1), sorted(ids))
        self.assertNotEqual(o1, o2)

    def test_access_log_chain_and_tamper_detection(self):
        log = sampler.AccessLog()
        log.append("custodian", "a" * 64, "draw", "2026-12-12T00:00:00Z")
        log.append("custodian", "b" * 64, "seal", "2026-12-12T00:01:00Z")
        self.assertTrue(log.verify())
        self.assertTrue(log.verify(expected_head=log.head_hash))
        tampered = copy.deepcopy(log)
        tampered.entries[0]["purpose"] = "peek"
        self.assertFalse(tampered.verify())
        # Truncation: chain alone still verifies, head pin catches it.
        truncated = copy.deepcopy(log)
        truncated.entries.pop()
        self.assertTrue(truncated.verify())
        self.assertFalse(truncated.verify(expected_head=log.head_hash))
        # Strict schema: extra field / bad hash / naive timestamp.
        extra = copy.deepcopy(log)
        extra.entries[0]["note"] = "x"
        self.assertFalse(extra.verify())
        with self.assertRaises(HoldError):
            sampler.AccessLog.from_entries(extra.entries)
        with self.assertRaises(HoldError):
            log.append("custodian", "hash-a", "draw", "2026-12-12T00:02:00Z")
        with self.assertRaises(HoldError):
            log.append("custodian", "c" * 64, "draw", "2026-12-12T00:02:00")

    def test_state_machine_guards(self):
        sampler.check_transition("FREEZE_CLOSED", "RULE")
        with self.assertRaises(HoldError):  # unblind too early
            sampler.check_transition("MAIN_WAVE", "UNBLINDED")
        with self.assertRaises(HoldError):  # skip stages
            sampler.check_transition("FREEZE_OPEN", "MAIN_WAVE")
        with self.assertRaises(HoldError):  # leave HOLD silently
            sampler.check_transition("HOLD", "RULE")
        with self.assertRaises(HoldError):  # decision but no origin
            sampler.check_transition("HOLD", "RULE", recorded_decision=True)
        with self.assertRaises(HoldError):  # exit to non-origin state
            sampler.check_transition(
                "HOLD",
                "MAIN_WAVE",
                recorded_decision=True,
                hold_origin="RULE",
            )
        sampler.check_transition(
            "HOLD", "RULE", recorded_decision=True, hold_origin="RULE"
        )
        sampler.check_transition("HOLD", "ABORT")

    def test_hold_never_exits_to_unblinded_or_holdout_eval(self):
        for decision in (True, "HOLD", "UNBLINDED"):
            with self.assertRaises(HoldError):
                sampler.check_transition(
                    "HOLD",
                    "UNBLINDED",
                    recorded_decision=decision,
                    hold_origin="BLIND_EVAL_FIXED",
                )
        with self.assertRaises(HoldError):
            sampler.check_transition(
                "HOLD",
                "HOLDOUT_EVAL",
                recorded_decision=True,
                hold_origin="UNBLINDED",
            )
        with self.assertRaises(HoldError):  # origin itself forbidden
            sampler.check_transition(
                "HOLD",
                "UNBLINDED",
                recorded_decision=True,
                hold_origin="UNBLINDED",
            )


class TestPower(unittest.TestCase):
    def test_mu_at_threshold_caps_power_near_half(self):
        self.assertAlmostEqual(power.mae_power(120, 1.0, 2), 0.5, places=6)
        self.assertIsNone(power.required_n(1.0, 2, cap=5000))

    def test_power_monotone_in_n_and_mu(self):
        self.assertLess(power.mae_power(36, 1.5, 3), power.mae_power(120, 1.5, 3))
        self.assertLess(power.mae_power(120, 1.25, 3), power.mae_power(120, 1.5, 3))

    def test_reference_values_match_b4_table(self):
        # phase-b-b4-statistik.md section 5.1, n=48 row (rounded there).
        self.assertAlmostEqual(power.mae_power(48, 1.25, 2), 0.81, delta=0.01)
        self.assertAlmostEqual(power.mae_power(48, 1.5, 4), 0.74, delta=0.01)
        self.assertEqual(power.required_n(1.25, 3), 102)
        self.assertEqual(power.required_n(1.5, 4), 56)

    def test_false_adoption_small_at_mu_zero(self):
        self.assertLess(power.mae_power(120, 0.0, 3), 0.01)

    def test_binomial_gates(self):
        self.assertAlmostEqual(
            power.binom_ge(12, 10, 0.5),
            sum(power.comb(12, i) for i in (10, 11, 12)) / 4096,
        )
        self.assertEqual(power.tables()["pairs_sign"]["critical_k_alpha05"], 37)

    def test_icc_ci_narrows_with_n(self):
        lo24, hi24 = power.icc_ci_bonett(0.80, 24)
        lo120, hi120 = power.icc_ci_bonett(0.80, 120)
        self.assertLess(hi120 - lo120, hi24 - lo24)
        self.assertLess(lo120, 0.80)
        self.assertGreater(hi120, 0.80)


if __name__ == "__main__":
    unittest.main()


class TestReviewFixes20261212(unittest.TestCase):
    """Fresh-Eye B3 P1: pairs=holdout partition, exact freeze values."""

    def test_pairs_partition_holdout_not_calibration(self):
        result = run_synthetic().run()
        for ctx in result["contexts"].values():
            holdout = {oid for c in ctx["stages"]["holdout"]["cells"].values()
                       for oid in c["drawn"]}
            calib = {oid for c in ctx["stages"]["calibration"]["cells"].values()
                     for oid in c["drawn"]}
            paired = {oid for pair in ctx["pairs"] for oid in pair}
            self.assertEqual(paired, holdout)
            self.assertFalse(paired & calib)
            self.assertEqual(len(ctx["retest"]), 12)
            self.assertTrue(set(ctx["retest"]) <= calib)

    def test_exact_freeze_values_enforced(self):
        with self.assertRaises(HoldError):
            run_synthetic(config_mut=lambda c: c.update(retest_n=13))
        def totals(c):
            c["holdout_delta_totals"] = {"DELTA_UNKNOWN": 29, "DELTA_ZERO": 43,
                                         "DELTA_POS": 24, "DELTA_NEG": 24}
        with self.assertRaises(HoldError):
            run_synthetic(config_mut=totals)
        def pod(f):
            f["contexts"][0]["context"]["pod_size"] = 4
        with self.assertRaises(HoldError):
            run_synthetic(frame_mut=pod)
        def bracket(f):
            f["contexts"][0]["context"]["bracket"] = "B4"
        with self.assertRaises(HoldError):
            run_synthetic(frame_mut=bracket)
