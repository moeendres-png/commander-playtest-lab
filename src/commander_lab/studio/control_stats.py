"""Control arm statistics and the gate fold of a control campaign (#1927, SIMULATE).

Pure functions over plain values; no store, file or engine access. The criteria are the ones
the #1528 plans and controls report state, plus the Lead decisions of 2026-11-29 recorded at the
top of ``docs/analysis-reports/control_arm_gate_design_1927_20261129.md``:

* negative control: the 95 % cluster-t interval of the difference contains 0, or the spread is
  zero (``difference_pp == 0`` and ``tied_pairs == pairs_completed``);
* positive control: sign only (``variant_worse``: the whole interval below 0), no tolerance;
* analytic control: chi-square with 2 degrees of freedom on the bins 0-1 / 2-4 / 5+ lands of the
  first dealt hand against the exact hypergeometric distribution, alpha 0.01 per arm.

Nothing here can report ``PASS`` from an empty or absent result: an input that does not carry
the needed fields gives ``UNKNOWN`` (``UNKNOWN != PASS``). Criteria the sources do not give are
named constants set to ``None``; they are listed by :func:`unapplied_criteria` in every report
and never replaced by a default number. A real engine run of any control is ``NOT_RUN`` in the
cloud container; this module is tested with fixtures only. Results stay ``SIMULATED_RESULT``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from fractions import Fraction
from math import comb
from typing import Final

PENDING: Final = "PENDING"
RUNNING: Final = "RUNNING"
PASS: Final = "PASS"
FAIL: Final = "FAIL"
FAIL_CLOSED: Final = "FAIL_CLOSED"
NOT_RUN: Final = "NOT_RUN"
UNKNOWN: Final = "UNKNOWN"
STATES: Final = (PENDING, RUNNING, PASS, FAIL, FAIL_CLOSED, NOT_RUN, UNKNOWN)

#: Alpha of the analytic check per arm. Only plan A1 of #1528 states a number (``p >= 0.01``).
ANALYTIC_ALPHA: Final = 0.01
ANALYTIC_ALPHA_SOURCE: Final = "alpha from plan A1"
#: Decision 6: an expected bin count below this makes the analytic result UNKNOWN.
MIN_EXPECTED_BIN_COUNT: Final = 5.0
HAND_SIZE: Final = 7
DEFAULT_BINS: Final[tuple[tuple[int, int], ...]] = ((0, 1), (2, 4), (5, 7))

#: Not derivable from #1528 (decision 9): ``None`` means UNKNOWN, never a default number. A
#: criterion with a value here would need an explicit Lead decision and a test.
NEGATIVE_DELTA_BOUND_PP: Final[float | None] = None
POSITIVE_CONTRAST_TOLERANCE_PP: Final[float | None] = None
MIN_HANDS: Final[int | None] = None
MULTIPLICITY_CORRECTION: Final[str | None] = None

DIRECTIONS: Final = ("variant_worse", "variant_better")


def unapplied_criteria() -> list[str]:
    """Names of the criteria that are UNKNOWN (constant ``None``), sorted; shown in the report."""
    named = {
        "NEGATIVE_DELTA_BOUND_PP": NEGATIVE_DELTA_BOUND_PP,
        "POSITIVE_CONTRAST_TOLERANCE_PP": POSITIVE_CONTRAST_TOLERANCE_PP,
        "MIN_HANDS": MIN_HANDS,
        "MULTIPLICITY_CORRECTION": MULTIPLICITY_CORRECTION,
    }
    return sorted(name for name, value in named.items() if value is None)


# -- exact hypergeometric arithmetic ----------------------------------------------------------


def at_least_lands(library: int, lands: int, draws: int, minimum: int) -> Fraction | None:
    """Exact hypergeometric chance to hold at least ``minimum`` lands among ``draws`` cards
    of a ``library`` with ``lands`` lands; ``None`` when the draw does not fit the library."""
    if library <= 0 or draws > library or lands < 0 or lands > library or draws < 0:
        return None
    total = comb(library, draws)
    hits = sum(
        comb(lands, held) * comb(library - lands, draws - held)
        for held in range(max(0, minimum), min(lands, draws) + 1)
    )
    return Fraction(hits, total)


def _check_bins(hand: int, bins: Sequence[tuple[int, int]]) -> None:
    expected_low = 0
    for low, high in bins:
        if low != expected_low or high < low:
            raise ValueError("bins must partition the hand sizes 0..hand without gaps")
        expected_low = high + 1
    if expected_low != hand + 1:
        raise ValueError("bins must partition the hand sizes 0..hand without gaps")


def bin_probabilities(
    library: int, lands: int, hand: int, bins: Sequence[tuple[int, int]]
) -> list[float]:
    """Exact probability of each bin of lands in a ``hand``-card draw from ``library`` cards
    holding ``lands`` lands (difference of two exact upper tails)."""
    _check_bins(hand, bins)
    out: list[float] = []
    for low, high in bins:
        upper = at_least_lands(library, lands, hand, low)
        beyond = at_least_lands(library, lands, hand, high + 1)
        if upper is None or beyond is None:
            raise ValueError("the draw does not fit the library")
        out.append(float(upper - beyond))
    return out


def hypergeometric_moments(library: int, lands: int, hand: int) -> tuple[float, float]:
    """Mean and standard deviation of the number of lands in the hand (exact)."""
    singles = bin_probabilities(library, lands, hand, tuple((k, k) for k in range(hand + 1)))
    mean = sum(k * p for k, p in enumerate(singles))
    variance = sum(p * (k - mean) ** 2 for k, p in enumerate(singles))
    return mean, math.sqrt(variance)


def chi2_sf_df2(statistic: float) -> float:
    """Survival function of the chi-square distribution with 2 degrees of freedom."""
    return math.exp(-max(0.0, statistic) / 2.0)


def chi2_sf(statistic: float, df: int) -> float:
    """Survival function of the chi-square distribution for 1 or 2 degrees of freedom (the
    analytic check has at most three bins); closed forms, no dependency."""
    if df == 1:
        return math.erfc(math.sqrt(max(0.0, statistic) / 2.0))
    if df == 2:
        return chi2_sf_df2(statistic)
    raise ValueError("only 1 or 2 degrees of freedom are supported")


def analytic_method_note() -> str:
    """The rule the analytic check applies, as shown in every report."""
    return (
        "chi-square on the lands of the first dealt hand (bins 0-1 / 2-4 / 5+) against the exact "
        f"hypergeometric law, alpha {ANALYTIC_ALPHA:g} ({ANALYTIC_ALPHA_SOURCE}) per arm, no "
        "multiplicity correction; when an expected bin count is < "
        f"{MIN_EXPECTED_BIN_COUNT:g}, adjacent bins are merged (5+ into 2-4, then 0-1) until "
        "every expected count is >= "
        f"{MIN_EXPECTED_BIN_COUNT:g}, df = bins - 1; fewer than 2 bins left: UNKNOWN"
    )


def _verdict(
    state: str, reason: str, details: Mapping[str, object] | None = None
) -> dict[str, object]:
    return {"state": state, "reason": reason, "details": dict(details or {})}


def _merge_small_bins(
    bins: Sequence[tuple[int, int]], probabilities: Sequence[float], n: int
) -> list[tuple[int, int, float]]:
    """Merge the bin with the smallest expected count into its adjacent bin (the neighbour with
    the smaller expected count) until every expected count is at least the minimum or one bin
    is left. For the three bins 0-1 / 2-4 / 5+ this merges 5+ into 2-4 first, then 0-1."""
    groups = [(low, high, p) for (low, high), p in zip(bins, probabilities, strict=True)]
    while len(groups) > 1:
        smallest = min(range(len(groups)), key=lambda i: n * groups[i][2])
        if n * groups[smallest][2] >= MIN_EXPECTED_BIN_COUNT:
            break
        near = [i for i in (smallest - 1, smallest + 1) if 0 <= i < len(groups)]
        other = min(near, key=lambda i: (n * groups[i][2], i))
        first, second = sorted((smallest, other))
        low, _, p_low = groups[first]
        _, high, p_high = groups[second]
        groups[first : second + 1] = [(low, high, p_low + p_high)]
    return groups


def analytic_verdict(
    *,
    land_counts: Sequence[int],
    library: int | None,
    lands: int | None,
    hand_size: int = HAND_SIZE,
    bins: Sequence[tuple[int, int]] = DEFAULT_BINS,
    alpha: float = ANALYTIC_ALPHA,
) -> dict[str, object]:
    """Chi-square of the observed lands per first hand against the exact distribution.

    ``land_counts``: one number of lands per distinct first dealt hand of one arm; ``lands``
    and ``library`` come from the arm's resolved deck, never from the user. UNKNOWN without a
    hand, without a land count, or when merging adjacent bins with an expected count below 5
    leaves fewer than 2 bins; otherwise PASS when ``p >= alpha`` and FAIL below it, with
    df = bins - 1 on the merged binning. The original and merged bins, df, expected counts and
    alpha are reported, so the audit trail shows exactly what was tested."""
    if len(bins) != 3:
        raise ValueError("the analytic check is defined for three bins (df <= 2)")
    if lands is None or library is None or library <= 0 or lands < 0 or lands > library:
        return _verdict(UNKNOWN, "no land count of the arm's deck (K, N unknown)")
    n = len(land_counts)
    if n == 0:
        return _verdict(UNKNOWN, "no usable first dealt hand (n = 0)", {"n": 0})
    probs = bin_probabilities(library, lands, hand_size, bins)
    groups = _merge_small_bins(bins, probs, n)
    merged_bins = [[low, high] for low, high, _ in groups]
    observed = [sum(1 for c in land_counts if low <= c <= high) for low, high, _ in groups]
    expected = [n * p for _, _, p in groups]
    df = len(groups) - 1
    merged = len(groups) != len(bins)
    details: dict[str, object] = {
        "n": n,
        "library": library,
        "lands": lands,
        "bins_original": [list(b) for b in bins],
        "bins": merged_bins,
        "merged": merged,
        "df": df,
        "observed": observed,
        "expected": [round(e, 4) for e in expected],
        "probabilities": [round(p, 6) for _, _, p in groups],
        "alpha": alpha,
        "alpha_source": ANALYTIC_ALPHA_SOURCE,
        "mean_observed": round(sum(land_counts) / n, 4),
        "mean_expected": round(hypergeometric_moments(library, lands, hand_size)[0], 4),
    }
    shown = " / ".join(f"{low}-{high}" for low, high in merged_bins)
    details["note"] = (
        f"bins {shown}"
        + (" (adjacent bins merged: expected count < 5)" if merged else "")
        + f"; df {df}; alpha {alpha:g} ({ANALYTIC_ALPHA_SOURCE})"
    )
    if df < 1 or any(e <= 0.0 for e in expected):
        return _verdict(
            UNKNOWN,
            f"fewer than 2 bins left after merging bins with expected count < "
            f"{MIN_EXPECTED_BIN_COUNT:g} (n = {n}): no test, result UNKNOWN (never PASS)",
            details,
        )
    chi2 = sum((o - e) ** 2 / e for o, e in zip(observed, expected, strict=True))
    p_value = chi2_sf(chi2, df)
    details["chi2"] = round(chi2, 4)
    details["p_value"] = round(p_value, 6)
    if p_value >= alpha:
        return _verdict(
            PASS, f"p = {p_value:.4f} >= alpha {alpha:g} ({ANALYTIC_ALPHA_SOURCE})", details
        )
    return _verdict(
        FAIL, f"p = {p_value:.4f} < alpha {alpha:g}: hands contradict the exact law", details
    )


# -- negative and positive control ------------------------------------------------------------


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return float(value)


def _whole(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _interval(value: object) -> tuple[float, float] | None:
    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) != 2:
        return None
    low, high = _number(value[0]), _number(value[1])
    return None if low is None or high is None or low > high else (low, high)


def _series_details(result: Mapping[str, object]) -> dict[str, object]:
    only_variant = _whole(result.get("variant_only_wins"))
    only_base = _whole(result.get("baseline_only_wins"))
    return {
        "pairs_completed": _whole(result.get("pairs_completed")),
        "difference_pp": _number(result.get("difference_pp")),
        "difference_ci95_pp": result.get("difference_ci95_pp"),
        "detectable_difference_pp": _number(result.get("detectable_difference_pp")),
        "tied_pairs": _whole(result.get("tied_pairs")),
        "discordant_pairs": (
            None if only_variant is None or only_base is None else only_variant + only_base
        ),
    }


def _clusters(result: Mapping[str, object]) -> int:
    seeds = result.get("seeds_completed")
    return len(set(seeds)) if isinstance(seeds, Sequence) and not isinstance(seeds, str) else 0


def negative_verdict(result: Mapping[str, object]) -> dict[str, object]:
    """#1528 rule: the 95 % cluster-t interval contains 0, or the spread is zero and the
    difference is exactly 0 with every pair tied. Fewer than 2 seed clusters or a missing
    estimate is UNKNOWN. The discordant count is reported, no strict mode, no bound."""
    details = _series_details(result)
    delta = details["difference_pp"]
    if delta is None:
        return _verdict(UNKNOWN, "no difference estimate in the series result", details)
    interval = _interval(result.get("difference_ci95_pp"))
    if interval is not None:
        low, high = interval
        if low <= 0.0 <= high:
            return _verdict(PASS, f"95 % CI [{low:g}; {high:g}] pp contains 0", details)
        return _verdict(FAIL, f"95 % CI [{low:g}; {high:g}] pp excludes 0: arms differ", details)
    if _clusters(result) < 2:
        return _verdict(UNKNOWN, "fewer than 2 seed clusters: no interval", details)
    done, tied = details["pairs_completed"], details["tied_pairs"]
    if delta == 0.0 and isinstance(done, int) and done > 0 and tied == done:
        return _verdict(PASS, "zero spread: difference 0 pp, every pair tied", details)
    return _verdict(FAIL, "zero spread but the difference is not 0 pp", details)


def positive_verdict(result: Mapping[str, object], direction: str) -> dict[str, object]:
    """#1528 rule, sign only: ``variant_worse`` needs the whole 95 % interval below 0
    (``variant_better``: above 0). An interval holding 0 is FAIL_CLOSED (not shown, with the
    detection limit in the reason); an interval on the wrong side is FAIL."""
    details = _series_details(result)
    if direction not in DIRECTIONS:
        return _verdict(UNKNOWN, f"unknown expected direction {direction!r}", details)
    interval = _interval(result.get("difference_ci95_pp"))
    if interval is None:
        return _verdict(UNKNOWN, "no 95 % interval in the series result", details)
    low, high = interval
    worse = direction == "variant_worse"
    if (worse and high < 0.0) or (not worse and low > 0.0):
        return _verdict(PASS, f"95 % CI [{low:g}; {high:g}] pp on the expected side", details)
    if (worse and low > 0.0) or (not worse and high < 0.0):
        return _verdict(FAIL, f"95 % CI [{low:g}; {high:g}] pp on the wrong side of 0", details)
    limit = details["detectable_difference_pp"]
    shown = "unknown" if limit is None else f"{limit:g}"
    return _verdict(
        FAIL_CLOSED,
        f"95 % CI [{low:g}; {high:g}] pp contains 0: contrast not shown "
        f"(detectable difference {shown} pp)",
        details,
    )


def fold_arms(states: Sequence[str]) -> str:
    """The state of an analytic control from the states of its arms: PASS only when there is at
    least one arm and every arm is PASS (a fold over zero arms is UNKNOWN, never PASS); any FAIL
    is FAIL; everything else is UNKNOWN."""
    if not states:
        return UNKNOWN
    if all(state == PASS for state in states):
        return PASS
    if FAIL in states:
        return FAIL
    return UNKNOWN


# -- gate fold --------------------------------------------------------------------------------


def fold_gate(states: Mapping[str, str], *, gate_on: bool = True) -> dict[str, object]:
    """One gate state from the states of the controls.

    PASS only when there is at least one control and every one is PASS. FAIL or FAIL_CLOSED
    anywhere closes the gate (FAIL_CLOSED, terminal). Otherwise the state is the first of
    RUNNING, PENDING, UNKNOWN (NOT_RUN and anything unrecognised count as UNKNOWN). With the
    gate off the state is still computed and shown, but nothing blocks."""
    known = {name: (state if state in STATES else UNKNOWN) for name, state in states.items()}
    values = set(known.values())
    if not known:
        state = UNKNOWN
    elif values == {PASS}:
        state = PASS
    elif values & {FAIL, FAIL_CLOSED}:
        state = FAIL_CLOSED
    elif RUNNING in values:
        state = RUNNING
    elif PENDING in values:
        state = PENDING
    else:
        state = UNKNOWN
    reasons = [f"{name}: {value}" for name, value in sorted(known.items()) if value != PASS]
    if not known:
        reasons = ["no control: nothing to pass"]
    return {
        "state": state,
        "blocking": gate_on and state != PASS,
        "reasons": reasons,
        "mode_text": "gate on" if gate_on else "gate off",
        "controls": dict(sorted(known.items())),
    }
