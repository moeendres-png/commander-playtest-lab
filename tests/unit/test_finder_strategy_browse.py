import hashlib
import json
import unittest
from dataclasses import asdict, replace
from datetime import date

from commander_lab.studio.finder_strategy_browse import (
    CHULANE,
    TAM,
    Coverage,
    LocalCard,
    Scope,
    coverage_for_scope,
    project,
)

A = "11111111-1111-4111-8111-111111111111"
B = "22222222-2222-4222-8222-222222222222"
TODAY = date(2026, 12, 14)
SCOPE = Scope(CHULANE, "archidekt", 4, "ramp", "2026-12-13", "f" * 64, 20)
CARD = LocalCard(A, "Example", True, True, True, frozenset("UG"))


def payload(scope=SCOPE, **changes):
    obj = {"schema": "cpl.strategy.reviewed.v1", **asdict(scope), "hits": {A: 2}, **changes}
    return json.dumps(obj).encode()


class StrategyTest(unittest.TestCase):
    def setUp(self):
        self.lookups = []
        self.catalog = {A: CARD}

    def read(self, raw, scope=SCOPE, pin=None):
        def resolve(oid):
            self.lookups.append(oid)
            return self.catalog.get(oid)

        return project(
            raw,
            expected=scope,
            approved_sha256=pin or hashlib.sha256(raw).hexdigest(),
            today=TODAY,
            resolve=resolve,
        )

    def test_scopes_and_unmatched(self):
        for cmd, plan in [
            (CHULANE, "landfall"),
            (CHULANE, "card_advantage"),
            (CHULANE, "ramp"),
            (TAM, "planeswalkers"),
        ]:
            for b in (4, 5):
                for s in ("archidekt", "edhrec"):
                    scope = replace(SCOPE, commander=cmd, plan=plan, bracket=b, source=s)
                    result = self.read(payload(scope, hits={A: 2, B: 20}), scope)
                    self.assertEqual(result.scope, scope)
                    self.assertEqual(result.coverage, Coverage.PARTIAL)
                    self.assertEqual(result.unmatched, 1)
                    self.assertEqual([(c.oracle_id, c.hits) for c in result.observations], [(A, 2)])

    def test_scope_must_match_reviewed_request(self):
        for changed in [
            {"schema": "raw"},
            {"bracket": 5},
            {"bracket": 4.0},
            {"source": "edhrec"},
            {"plan": "landfall"},
            {"commander": TAM},
            {"denominator": 21},
            {"snapshot": "2026-12-12"},
            {"source_sha256": "e" * 64},
            {"price": 1},
            {"owned": True},
            {"decks": []},
        ]:
            with self.assertRaises(ValueError):
                self.read(payload(**changed))
        with self.assertRaises(ValueError):
            self.read(payload(), pin="0" * 64)
        self.assertEqual(self.lookups, [])

    def test_unsafe_approved_scopes_fail_closed(self):
        for changed in [
            {"bracket": 3},
            {"bracket": True},
            {"source": "pooled"},
            {"plan": "planeswalkers"},
            {"commander": TAM},
            {"denominator": 19},
            {"snapshot": "2026-12-15"},
            {"snapshot": "20261213"},
            {"source_sha256": "0"},
        ]:
            scope = replace(SCOPE, **changed)
            with self.assertRaises(ValueError):
                self.read(payload(scope), scope)
        self.assertEqual(self.lookups, [])

    def test_absence_does_not_infer_non_use(self):
        self.assertEqual(coverage_for_scope(None, today=TODAY), Coverage.UNKNOWN)
        for size in (0, 1, 19):
            self.assertEqual(
                coverage_for_scope(replace(SCOPE, denominator=size), today=TODAY), Coverage.THIN
            )
        self.assertEqual(coverage_for_scope(SCOPE, today=TODAY), Coverage.ELIGIBLE)
        self.assertEqual(self.lookups, [])
        result = self.read(payload(hits={B: 2}))
        self.assertEqual(result.coverage, Coverage.PARTIAL)
        self.assertEqual(result.observations, ())
        self.assertEqual(result.unmatched, 1)

    def test_bad_rows_hold_whole_cohort_before_lookup(self):
        for hits in [
            {},
            {A: 2, B: 1},
            {A: 0},
            {A: 20.0},
            {A: True},
            {A: 21},
            {CHULANE: 2},
            {"alias": 2},
            {A.replace("-", ""): 2},
        ]:
            with self.assertRaises(ValueError):
                self.read(payload(hits=hits))
        with self.assertRaises(ValueError):
            self.read(payload().replace(b'"hits":', b'"hits": {}, "hits":'))
        with self.assertRaises(ValueError):
            self.read(payload().replace(b": 2}", b': 2, "' + A.encode() + b'": 3}'))
        self.assertEqual(self.lookups, [])

    def test_fail_closed_catalog(self):
        for changed in [
            {"oracle_id": B},
            {"color_identity": frozenset("R")},
            {"paper": False},
            {"commander_legal": False},
            {"supported_front": False},
            {"name": " "},
        ]:
            self.catalog[A] = replace(CARD, **changed)
            with self.assertRaises(ValueError):
                self.read(payload())
