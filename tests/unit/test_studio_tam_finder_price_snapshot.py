"""Synthetic-only tests for owner-local Scryfall Finder price display."""

from __future__ import annotations

import hashlib
import json
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from commander_lab.studio.tam_finder_price_snapshot import (
    MAX_BYTES,
    MAX_ROWS,
    parse_finder_price_snapshot,
)

A = "00000000-0000-0000-0000-000000000001"
B = "00000000-0000-0000-0000-000000000002"
C = "00000000-0000-0000-0000-000000000003"
D = "00000000-0000-0000-0000-000000000004"
STAMP = "2026-12-11T10:06:20.230+00:00"
NOW = datetime(2026, 12, 12, tzinfo=UTC)


def _card(oracle: str, **fields: object) -> dict[str, object]:
    return {
        "name_roh": "Synthetic title",
        "status": "karte",
        "oracle_name": "Witness",
        "oracle_id": oracle,
        "eur_preis": 1.24,
        "variante": "nonfoil",
        "set": "syn",
        "sammlernummer": "12a",
        "eur_median_printings": 15,
        "preisart": "guenstigste Variante (Cardmarket-Trend)",
        "quelle": "Scryfall (Cardmarket-Trend EUR)",
        "bulk_stand": STAMP,
        "abruf": "2026-12-12T23:15:00.000+00:00",
    } | fields


def _snapshot(*rows: dict[str, object]) -> bytes:
    return json.dumps(rows).encode()


class FinderSnapshotTests(unittest.TestCase):
    def test_only_exact_scoped_ids_receive_labeled_print_estimates(self) -> None:
        data = _snapshot(
            _card(A),
            _card(B, variante="foil (kein Nonfoil-Trend)", eur_preis=2.53),
            _card(C),
            {
                "name_roh": "Synthetic section heading",
                "status": "nicht_karte_oder_decktitel",
                "oracle_id": None,
                "oracle_name": None,
                "eur_preis": None,
                "eur_median_printings": None,
                "variante": None,
                "set": None,
                "sammlernummer": None,
                "preisart": None,
            },
        )
        parsed = parse_finder_price_snapshot(data, eligible_oracle_ids=[A, A, B, D])
        self.assertEqual(parsed.coverage(now=NOW), (2, 3, "current"))
        self.assertEqual(parsed.file_sha256, hashlib.sha256(data).hexdigest())
        self.assertEqual(parsed.as_of, datetime.fromisoformat(STAMP))
        a = parsed.estimate(A, now=NOW)
        b = parsed.estimate(B, now=NOW)
        assert a is not None and b is not None
        self.assertEqual(
            (a.eur_cents, a.archive_set_code, a.archive_collector_number), (124, "syn", "12a")
        )
        self.assertEqual((a.finish, b.finish), ("nonfoil", "foil_fallback"))
        self.assertIsNone(parsed.estimate(C, now=NOW))
        self.assertIsNone(parsed.estimate(D, now=NOW))

    def test_owner_shape_accepts_an_uppercase_ascii_set_with_a_canonical_unpriced_card(
        self,
    ) -> None:
        unpriced = _card(
            B,
            status="karte_ohne_eur_trend",
            eur_preis=None,
            eur_median_printings=None,
            variante=None,
            set=None,
            sammlernummer=None,
            preisart=None,
        )
        parsed = parse_finder_price_snapshot(
            _snapshot(_card(A, set="SYN1"), unpriced), eligible_oracle_ids=[A, B]
        )
        estimate = parsed.estimate(A, now=NOW)
        assert estimate is not None
        self.assertEqual((estimate.eur_cents, estimate.archive_set_code), (124, "syn1"))
        self.assertEqual(parsed.coverage(now=NOW), (1, 2, "current"))
        self.assertIsNone(parsed.estimate(B, now=NOW))

    def test_mixed_case_aliases_share_a_quote_but_different_sets_do_not(self) -> None:
        parsed = parse_finder_price_snapshot(
            _snapshot(
                _card(A, set="SYN"),
                _card(A, set="sYn", name_roh="Synthetic alias"),
                _card(B, set="SYN"),
                _card(B, set="SYN1"),
            ),
            eligible_oracle_ids=[A, B],
        )
        estimate = parsed.estimate(A, now=NOW)
        assert estimate is not None
        self.assertEqual(estimate.archive_set_code, "syn")
        self.assertIsNone(parsed.estimate(B, now=NOW))
        self.assertEqual(parsed.coverage(now=NOW), (1, 2, "current"))

    def test_set_validation_stays_ascii_alphanumeric_and_does_not_trim(self) -> None:
        for invalid in ("S\u212aN", "s\u0130n", "SYN ", " SY", "S-Y"):
            with self.subTest(set_code=invalid):
                parsed = parse_finder_price_snapshot(
                    _snapshot(_card(A, set=invalid), _card(B)),
                    eligible_oracle_ids=[A, B],
                )
                self.assertIsNone(parsed.estimate(A, now=NOW))
                self.assertEqual(parsed.coverage(now=NOW), (1, 2, "current"))

    def test_same_id_exact_duplicate_keeps_one_conflicting_oracle_quarantines_all(self) -> None:
        data = _snapshot(
            _card(A),
            _card(A, name_roh="Other spelling"),
            _card(B, eur_preis=2),
            _card(B, eur_preis=3),
            _card(B, eur_preis=2),
        )
        parsed = parse_finder_price_snapshot(data, eligible_oracle_ids=[A, B])
        self.assertEqual(parsed.coverage(now=NOW), (1, 2, "current"))
        self.assertIsNone(parsed.estimate(B, now=NOW))

    def test_unknown_not_filled_by_median_other_finish_or_missing_status(self) -> None:
        for edits in (
            {"status": "karte_ohne_eur_trend"},
            {"eur_preis": None},
            {"eur_preis": 0},
            {"eur_preis": 0.001},
            {"eur_preis": "1.20"},
            {"eur_preis": True},
            {"eur_preis": float("NaN")},
            {"variante": "foil"},
            {"variante": None},
            {"set": ""},
            {"sammlernummer": ""},
        ):
            with self.subTest(edits=edits):
                parsed = parse_finder_price_snapshot(
                    _snapshot(_card(A, **edits)), eligible_oracle_ids=[A]
                )
                self.assertIsNone(parsed.estimate(A, now=NOW))
                self.assertEqual(parsed.coverage(now=NOW), (0, 1, "current"))

    def test_bounded_numeric_lexemes_ensure_exact_cents_without_large_coefficient(self) -> None:
        data = _snapshot(_card(A))
        ordinary = data.replace(b'"eur_preis": 1.24', b'"eur_preis": 1.24000', 1)
        parsed = parse_finder_price_snapshot(ordinary, eligible_oracle_ids=[A])
        value = parsed.estimate(A, now=NOW)
        assert value is not None
        self.assertEqual(value.eur_cents, 124)
        # A small boundary fixture, not a resource-exhaustion exercise.
        over_limit = ordinary.replace(b"1.24000", b"1.24" + b"0" * 24, 1)
        parsed = parse_finder_price_snapshot(over_limit, eligible_oracle_ids=[A])
        self.assertIsNone(parsed.estimate(A, now=NOW))

    def test_true_section_headings_only_and_conflicting_non_cards_refused(self) -> None:
        for conflict in (
            {"oracle_id": A},
            {"oracle_name": "Witness"},
            {"eur_preis": 1},
            {"eur_median_printings": 1},
            {"variante": "nonfoil"},
            {"set": "syn"},
            {"sammlernummer": "12a"},
            {"preisart": "guenstigste Variante (Cardmarket-Trend)"},
        ):
            with (
                self.subTest(field=next(iter(conflict))),
                self.assertRaisesRegex(ValueError, "non-card row contains"),
            ):
                noncard = {"status": "nicht_karte_oder_decktitel"} | conflict
                parse_finder_price_snapshot(_snapshot(_card(A), noncard), eligible_oracle_ids=[A])

    def test_submicrosecond_distinct_archive_instants_do_not_collapse_to_one(self) -> None:
        data = _snapshot(
            _card(A, bulk_stand="2026-12-11T10:06:20.2300001+00:00"),
            _card(B, bulk_stand="2026-12-11T10:06:20.2300009+00:00"),
        )
        with self.assertRaisesRegex(ValueError, "timezone-aware ISO instant"):
            parse_finder_price_snapshot(data, eligible_oracle_ids=[A, B])

    def test_out_of_range_offset_minutes_do_not_normalize_into_known_offset(self) -> None:
        data = _snapshot(
            _card(A, bulk_stand="2026-12-11T11:06:20.230+00:60"),
            _card(B, bulk_stand="2026-12-11T11:06:20.230+01:00"),
        )
        with self.assertRaisesRegex(ValueError, "timezone-aware ISO instant"):
            parse_finder_price_snapshot(data, eligible_oracle_ids=[A, B])

    def test_canonical_millis_microseconds_and_offsets_use_same_precise_instant(self) -> None:
        data = _snapshot(
            _card(A, bulk_stand="2026-12-11T10:06:20.230+00:00"),
            _card(B, bulk_stand="2026-12-11T11:06:20.230000+01:00"),
            _card(C, bulk_stand="2026-12-11T10:06:20.23Z"),
        )
        parsed = parse_finder_price_snapshot(data, eligible_oracle_ids=[A, B, C])
        self.assertEqual(parsed.as_of, datetime(2026, 12, 11, 10, 6, 20, 230000, tzinfo=UTC))
        self.assertEqual(parsed.coverage(now=NOW), (3, 3, "current"))
        no_fraction = parse_finder_price_snapshot(
            _snapshot(_card(A, bulk_stand="2026-12-11T10:06:20Z")), eligible_oracle_ids=[A]
        )
        self.assertEqual(no_fraction.as_of.microsecond, 0)
        for timestamp in (
            "2026-12-11 10:06:20Z",
            "2026-12-11T10:06:20,230Z",
            "2026-12-11T10:06:20+0000",
            "2026-12-11T10:06:20.230+00:00:15",
            "2026-12-11T10:06:20.\u0662\u0663\u0660Z",
            "2026-12-11T10:06:20.230Z\n",
        ):
            with (
                self.subTest(timestamp=timestamp),
                self.assertRaisesRegex(ValueError, "timezone-aware ISO instant"),
            ):
                parse_finder_price_snapshot(
                    _snapshot(_card(A, bulk_stand=timestamp)), eligible_oracle_ids=[A]
                )

    def test_timezone_normalization_overflow_becomes_validation_failure(self) -> None:
        for timestamp in ("0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-01:00"):
            with (
                self.subTest(timestamp=timestamp),
                self.assertRaisesRegex(ValueError, "timezone-aware ISO instant"),
            ):
                parse_finder_price_snapshot(
                    _snapshot(_card(A, bulk_stand=timestamp)), eligible_oracle_ids=[A]
                )

    def test_json_decoder_recursion_becomes_validation_failure(self) -> None:
        with (
            patch(
                "commander_lab.studio.tam_finder_price_snapshot.json.loads",
                side_effect=RecursionError,
            ),
            self.assertRaisesRegex(ValueError, "JSON nesting exceeds"),
        ):
            parse_finder_price_snapshot(_snapshot(_card(A)), eligible_oracle_ids=[A])

    def test_lower_is_current_same_finishes_and_never_uses_foil_fallback(self) -> None:
        data = _snapshot(
            _card(A, eur_preis=7),
            _card(B, eur_preis=2),
            _card(C, eur_preis=1, variante="foil (kein Nonfoil-Trend)"),
        )
        parsed = parse_finder_price_snapshot(data, eligible_oracle_ids=[A, B, C, D])
        self.assertTrue(parsed.lower_nonfoil_estimate(A, B, now=NOW))
        self.assertFalse(parsed.lower_nonfoil_estimate(B, A, now=NOW))
        self.assertFalse(parsed.lower_nonfoil_estimate(A, A, now=NOW))
        self.assertFalse(parsed.lower_nonfoil_estimate(A, C, now=NOW))
        self.assertFalse(parsed.lower_nonfoil_estimate(A, D, now=NOW))
        self.assertFalse(parsed.lower_nonfoil_estimate(A, B, now=NOW + timedelta(days=14)))

    def test_bulk_time_controls_freshness_not_download(self) -> None:
        parsed = parse_finder_price_snapshot(_snapshot(_card(A)), eligible_oracle_ids=[A])
        self.assertEqual(parsed.coverage(now=parsed.as_of), (1, 1, "current"))
        cutoff = parsed.as_of + timedelta(days=14)
        self.assertEqual(parsed.coverage(now=cutoff), (1, 1, "current"))
        later, earlier = cutoff + timedelta(microseconds=1), parsed.as_of - timedelta(seconds=1)
        self.assertEqual(parsed.coverage(now=later), (0, 1, "stale"))
        self.assertEqual(parsed.coverage(now=earlier), (0, 1, "future"))
        self.assertIsNone(parsed.estimate(A, now=later))
        with self.assertRaisesRegex(ValueError, "timezone"):
            parsed.coverage(now=datetime(2026, 12, 12))

    def test_mixed_source_or_clock_or_wrong_shape_refused(self) -> None:
        for data in (
            _snapshot(_card(A), _card(B, bulk_stand="2026-12-11T09:00:00Z")),
            _snapshot(_card(A, bulk_stand="2026-12-11")),
            _snapshot(_card(A, bulk_stand="2026-12-11T09:00:00")),
            _snapshot(_card(A, quelle="not this source")),
            _snapshot({"name": "Witness", "oracle_id": A, "eur_preis_je_kopie": 1}),
            _snapshot({"name_roh": "Witness", "status": "nicht_karte_oder_decktitel"}),
            _snapshot(_card("Witness")),
            b'[{"status":"karte","status":"nicht_karte_oder_decktitel"}]',
            b"{}",
            b"[true]",
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse_finder_price_snapshot(data, eligible_oracle_ids=[A])

    def test_bounded_input_and_exact_caller_scope(self) -> None:
        with self.assertRaisesRegex(ValueError, "byte limit"):
            parse_finder_price_snapshot(b" " * (MAX_BYTES + 1), eligible_oracle_ids=[A])
        with self.assertRaisesRegex(ValueError, "bounded array"):
            parse_finder_price_snapshot(b"[" + b"{}," * MAX_ROWS + b"{}]", eligible_oracle_ids=[A])
        with self.assertRaisesRegex(ValueError, "exact canonical"):
            parse_finder_price_snapshot(_snapshot(_card(A)), eligible_oracle_ids=["Witness"])


if __name__ == "__main__":
    unittest.main()
