"""Public card IDs, synthetic local quotes and exact-scope controls for #2239."""

from __future__ import annotations

import json
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

from commander_lab.studio.tam_budget_pairs import (
    Alternative,
    BudgetAlternatives,
    ScopedFinderMember,
    alternatives,
    candidate_id,
)
from commander_lab.studio.tam_finder_price_snapshot import parse_finder_price_snapshot

WILDS = "a75445d3-1303-4bb5-89ad-26ea93fecd48"
EXPANSE = "1bd3e453-aa21-4ee6-95c2-d6d920ee8e7a"
LORE = "78826359-fe63-44ad-adc4-a17ffcd710e4"
VISITS = "1b882a0e-0ede-4d1a-bd1a-9b7cffbcde8e"
FARSEEK = "495e52e6-4c2b-4574-9474-eadbdcc8b4ac"
ARCANE_SIGNET = "0bc7f093-bef0-4f1a-852c-4b75ebf54838"
TOWER = "0895c9b7-ae7d-4bb3-af17-3b75deb50a25"
NOW = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)
STAMP = NOW - timedelta(hours=5)


def witness(oracle_id, amount, *, stamp=STAMP, foil=False, edition="SYNT"):
    return {
        "oracle_id": oracle_id,
        "status": "karte",
        "eur_preis": amount,
        "variante": "foil (kein Nonfoil-Trend)" if foil else "nonfoil",
        "set": edition,
        "sammlernummer": "12a",
        "preisart": "guenstigste Variante (Cardmarket-Trend)",
        "quelle": "Scryfall (Cardmarket-Trend EUR)",
        "bulk_stand": stamp.isoformat(),
    }


def snapshot(*rows, eligible=(WILDS, EXPANSE)):
    return parse_finder_price_snapshot(json.dumps(rows).encode(), eligible_oracle_ids=eligible)


def scope(reference=WILDS, peer=EXPANSE, *, owner="not_owned", peer_owner="not_owned", draft=False):
    return {
        reference: ScopedFinderMember(reference, owner, False),
        peer: ScopedFinderMember(peer, peer_owner, draft),
    }


class BudgetPairTests(unittest.TestCase):
    def test_exact_peer_ids_are_symmetric_and_scoped(self):
        for reference, peer in (
            (WILDS, EXPANSE),
            (EXPANSE, WILDS),
            (LORE, VISITS),
            (VISITS, LORE),
        ):
            with self.subTest(reference=reference):
                self.assertEqual(candidate_id(reference), peer)
                self.assertEqual(
                    alternatives(
                        reference,
                        members=scope(reference, peer, peer_owner="owned"),
                        comparison=None,
                        now=NOW,
                    ).owned,
                    Alternative(peer, False),
                )

    def test_names_and_similar_general_jobs_do_not_substitute(self):
        for other in (FARSEEK, ARCANE_SIGNET, TOWER, WILDS.upper(), "Evolving Wilds"):
            with self.subTest(other=other):
                self.assertIsNone(candidate_id(other))
        self.assertIsNone(
            alternatives(LORE, members=scope(LORE, FARSEEK), comparison=Mock(), now=NOW)
        )

    def test_both_exact_ids_must_be_in_current_eligible_scope(self):
        comparator = Mock()
        for members in (
            {},
            {WILDS: ScopedFinderMember(WILDS, "not_owned", False)},
            {EXPANSE: ScopedFinderMember(EXPANSE, "not_owned", False)},
            {**scope(), EXPANSE: ScopedFinderMember(WILDS, "not_owned", False)},
            {**scope(), WILDS: ScopedFinderMember(EXPANSE, "not_owned", False)},
        ):
            with self.subTest(members=members):
                self.assertIsNone(
                    alternatives(WILDS, members=members, comparison=comparator, now=NOW)
                )
        comparator.lower_nonfoil_estimate.assert_not_called()

    def test_owned_peer_is_not_a_purchase_claim_and_needs_no_quote(self):
        comparator = Mock()
        for draft in (True, False, None):
            with self.subTest(draft=draft):
                self.assertEqual(
                    alternatives(
                        WILDS,
                        members=scope(owner="unknown", peer_owner="owned", draft=draft),
                        comparison=comparator,
                        now=NOW,
                    ),
                    BudgetAlternatives(
                        "tapped_basic_fetch_land", owned=Alternative(EXPANSE, draft)
                    ),
                )
        comparator.lower_nonfoil_estimate.assert_not_called()

    def test_known_not_owned_and_draft_eligibility_checked_before_price(self):
        comparator = Mock()
        cases = (
            scope(owner="owned"),
            scope(owner="unknown"),
            scope(peer_owner="unknown"),
            scope(draft=True),
            scope(draft=None),
        )
        for members in cases:
            with self.subTest(members=members):
                self.assertEqual(
                    alternatives(WILDS, members=members, comparison=comparator, now=NOW),
                    BudgetAlternatives("tapped_basic_fetch_land"),
                )
        self.assertEqual(
            alternatives(
                WILDS, members=scope(), comparison=comparator, now=NOW.replace(tzinfo=None)
            ),
            BudgetAlternatives("tapped_basic_fetch_land"),
        )
        comparator.lower_nonfoil_estimate.assert_not_called()

    def test_strictly_lower_nonfoil_quote_under_one_snapshot(self):
        comparison = snapshot(witness(WILDS, 2.01), witness(EXPANSE, 2))
        self.assertEqual(
            alternatives(WILDS, members=scope(), comparison=comparison, now=NOW),
            BudgetAlternatives("tapped_basic_fetch_land", cheaper=Alternative(EXPANSE, False)),
        )
        self.assertEqual(
            alternatives(EXPANSE, members=scope(), comparison=comparison, now=NOW),
            BudgetAlternatives("tapped_basic_fetch_land"),
        )
        forest_comparison = snapshot(
            witness(LORE, 1.99), witness(VISITS, 3.40), eligible=(LORE, VISITS)
        )
        self.assertEqual(
            alternatives(
                VISITS,
                members=scope(LORE, VISITS),
                comparison=forest_comparison,
                now=NOW,
            ),
            BudgetAlternatives("typed_forest_ramp", cheaper=Alternative(LORE, False)),
        )

    def test_equal_foil_missing_stale_future_ambiguous_never_means_cheaper(self):
        for label, rows in (
            ("equal", [witness(WILDS, 4), witness(EXPANSE, 4)]),
            ("foil peer", [witness(WILDS, 5), witness(EXPANSE, 1, foil=True)]),
            ("foil reference", [witness(WILDS, 5, foil=True), witness(EXPANSE, 1)]),
            ("missing", [witness(WILDS, 4)]),
            (
                "stale",
                [
                    witness(card, amount, stamp=NOW - timedelta(days=15))
                    for card, amount in ((WILDS, 4), (EXPANSE, 1))
                ],
            ),
            (
                "future",
                [
                    witness(card, amount, stamp=NOW + timedelta(seconds=1))
                    for card, amount in ((WILDS, 4), (EXPANSE, 1))
                ],
            ),
            (
                "conflicting",
                [witness(WILDS, 4), witness(EXPANSE, 1), witness(EXPANSE, 2, edition="SYN2")],
            ),
        ):
            with self.subTest(label=label):
                self.assertEqual(
                    alternatives(WILDS, members=scope(), comparison=snapshot(*rows), now=NOW),
                    BudgetAlternatives("tapped_basic_fetch_land"),
                )
        self.assertEqual(
            alternatives(WILDS, members=scope(), comparison=None, now=NOW),
            BudgetAlternatives("tapped_basic_fetch_land"),
        )

    def test_mixed_timestamp_or_source_never_constructs_comparison(self):
        for row in (
            witness(EXPANSE, 1, stamp=STAMP - timedelta(seconds=1)),
            {**witness(EXPANSE, 1), "quelle": "Not the approved snapshot source"},
        ):
            with self.assertRaises(ValueError):
                snapshot(witness(WILDS, 4), row)

    def test_replacement_does_not_pool_quotes_across_two_distinct_inputs(self):
        for comparison in (snapshot(witness(WILDS, 5)), snapshot(witness(EXPANSE, 1))):
            self.assertEqual(
                alternatives(WILDS, members=scope(), comparison=comparison, now=NOW),
                BudgetAlternatives("tapped_basic_fetch_land"),
            )
