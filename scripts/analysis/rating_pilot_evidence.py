"""Evaluate the documented reliability checks on supplied pilot responses.

This module does not interpret Oracle claims, authenticate model sessions,
perform adjudication, combine holistic and component judgments, or authorize
a release. These remain separately evidenced gates.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from itertools import combinations
from pathlib import Path
from statistics import median
from typing import Literal, TypedDict

if __package__:
    from .rating_v4_final_eval import icc_2_1
    from .rating_verification_common import _object
else:
    from rating_v4_final_eval import icc_2_1
    from rating_verification_common import _object

_FAMILIES = ("A", "B", "C")
_PANEL_SIZE = 48
_RETEST_SIZE = 12
_MIN_COMPLETE = 44
_MIN_ICC = 0.80
_MAX_PAIR_MEDIAN = 10
_MAX_PAIR_HIGH_FRACTION = 0.20
_MAX_RETEST_MEDIAN = 5
_MIN_RETEST_WITHIN_10 = 10
_MIN_DELAY = timedelta(hours=24)

Verdict = Literal["PASS", "FAIL", "UNVERIFIED"]
Scores = Mapping[str, int | None]
Retest = tuple[str | datetime, str | datetime, Scores]


class Reliability(TypedDict):
    checks: dict[str, Verdict]
    reliability_pass: bool
    counts: dict[str, int]
    diagnostics: dict[str, float | int | None]
    retest: dict[str, dict[str, float | int | None]]


def _when(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        result = value
    elif isinstance(value, str) and "T" in value:
        result = datetime.fromisoformat(value)
    else:
        raise ValueError("a timezone-qualified timestamp is required")
    if result.utcoffset() != timedelta(0):
        raise ValueError("timestamps must be recorded in UTC")
    return result


def _scores(values: Scores, size: int) -> None:
    if not isinstance(values, dict) or len(values) != size:
        raise ValueError(f"expected exactly {size} sampled identities")
    for candidate, value in values.items():
        if not isinstance(candidate, str) or not candidate.strip():
            raise ValueError("missing candidate identity")
        if value is not None and (type(value) is not int or not 0 <= value <= 100 or value % 5):
            raise ValueError("a response must be null or a score on the 5-point raster")


def _verdict(value: bool | None) -> Verdict:
    return "UNVERIFIED" if value is None else "PASS" if value else "FAIL"


def evaluate_reliability(panel: Mapping[str, Scores], retest: Mapping[str, Retest]) -> Reliability:
    """Apply the common #2108/#2272 criteria to one exact deck-context panel.

    Each input family and timestamp must be verified against a separate blind
    session ledger. Null values never enter an ICC or deviation calculation.
    """
    if set(panel) != set(_FAMILIES) or set(retest) != set(_FAMILIES):
        raise ValueError("the panel and retest must both have family slots A, B and C")
    for scores in panel.values():
        _scores(scores, _PANEL_SIZE)
    candidates = set(panel["A"])
    if any(set(scores) != candidates for scores in panel.values()):
        raise ValueError("panel slots disagree on the sample")

    triads: list[list[float]] = []
    differences: list[int] = []
    for candidate in sorted(candidates):
        known = [v for family in _FAMILIES if (v := panel[family][candidate]) is not None]
        if len(known) == len(_FAMILIES):
            triads.append([float(value) for value in known])
        differences.extend(abs(a - b) for a, b in combinations(known, 2))
    enough = len(triads) >= _MIN_COMPLETE
    coefficient = icc_2_1(triads) if enough else math.nan
    icc = coefficient if math.isfinite(coefficient) else None
    pair_median = median(differences) if differences else None
    pair_ge15 = sum(delta >= 15 for delta in differences)
    pair_fraction = pair_ge15 / len(differences) if differences else None

    by_family: dict[str, dict[str, float | int | None]] = {}
    timing: list[bool | None] = []
    retest_medians: list[bool | None] = []
    retest_within: list[bool | None] = []
    for family in _FAMILIES:
        item = retest[family]
        if not isinstance(item, (tuple, list)) or len(item) != 3:
            raise ValueError("expected initial completion, retest start and responses")
        completed, restarted, scores = item
        _scores(scores, _RETEST_SIZE)
        if not set(scores) <= candidates:
            raise ValueError("retest includes an identity outside the panel sample")
        delay = _when(restarted) - _when(completed)
        if delay < timedelta(0):
            raise ValueError("retest starts before the initial session completed")
        timing.append(delay >= _MIN_DELAY)
        deltas = [
            abs(original - again)
            for key, again in scores.items()
            if (original := panel[family][key]) is not None and again is not None
        ]
        midpoint = median(deltas) if len(deltas) == _RETEST_SIZE else None
        within = sum(delta <= 10 for delta in deltas)
        retest_medians.append(midpoint <= _MAX_RETEST_MEDIAN if midpoint is not None else None)
        retest_within.append(within >= _MIN_RETEST_WITHIN_10)
        by_family[family] = {
            "delay_seconds": delay.total_seconds(),
            "observed": len(deltas),
            "expected": _RETEST_SIZE,
            "median": midpoint,
            "within_10": within,
        }

    def all_slots(values: Sequence[bool | None]) -> Verdict:
        if False in values:
            return "FAIL"
        return "UNVERIFIED" if None in values else "PASS"

    checks: dict[str, Verdict] = {
        "complete_numeric_triads": _verdict(enough),
        "icc_2_1": _verdict(icc >= _MIN_ICC if icc is not None else None),
        "pair_median": _verdict(
            pair_median <= _MAX_PAIR_MEDIAN if enough and pair_median is not None else None
        ),
        "pair_ge15": _verdict(
            pair_fraction <= _MAX_PAIR_HIGH_FRACTION
            if enough and pair_fraction is not None
            else None
        ),
        "retest_timing": all_slots(timing),
        "retest_median": all_slots(retest_medians),
        "retest_within_10": all_slots(retest_within),
    }
    return {
        "checks": checks,
        "reliability_pass": all(value == "PASS" for value in checks.values()),
        "counts": {
            "expected_triads": _PANEL_SIZE,
            "complete_triads": len(triads),
            "observed_pairs": len(differences),
            "expected_pairs": _PANEL_SIZE * 3,
            "pairs_ge15": pair_ge15,
        },
        "diagnostics": {
            "icc_2_1": icc,
            "median_pair_difference": pair_median,
            "fraction_pair_difference_ge15": pair_fraction,
        },
        "retest": by_family,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "responses", type=Path, help="Private JSON with panel and retest response matrices"
    )
    args = parser.parse_args(argv)
    try:
        raw = args.responses.read_bytes()
        if len(raw) > 1024 * 1024:
            raise ValueError("response matrices too large")
        value = _object(raw, "pilot response matrices")
        if set(value) != {"panel", "retest"} or not all(
            isinstance(item, dict) for item in value.values()
        ):
            raise ValueError("expected panel and retest response matrices")
        report = evaluate_reliability(value["panel"], value["retest"])
    except (OSError, ValueError, TypeError) as error:
        parser.exit(2, f"Unusable pilot response matrix ({type(error).__name__})\n")
    print(
        json.dumps(
            {"evidence_class": "RELIABILITY_ARITHMETIC", "production_release": "BLOCKED", **report},
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0 if report["reliability_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
