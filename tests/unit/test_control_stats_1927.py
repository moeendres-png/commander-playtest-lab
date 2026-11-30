"""#1927: control arm statistics and the gate truth table (pure functions, no engine).

The fixtures are the published numbers of the #1528 controls report (N36, P27) and of its
hypergeometric table. Real-engine control runs are NOT_RUN: nothing here claims a measurement.
"""

from __future__ import annotations

import itertools
import math

import pytest

from commander_lab.studio import control_stats as cs

N36 = {
    "difference_pp": 0.0,
    "difference_ci95_pp": None,
    "detectable_difference_pp": None,
    "tied_pairs": 80,
    "pairs_completed": 80,
    "variant_only_wins": 0,
    "baseline_only_wins": 0,
    "seeds_completed": list(range(10000, 10020)),
}
P27 = {
    "difference_pp": -7.5,
    "difference_ci95_pp": [-18.951, 3.951],
    "detectable_difference_pp": 16.162,
    "tied_pairs": 64,
    "pairs_completed": 80,
    "variant_only_wins": 5,
    "baseline_only_wins": 11,
    "seeds_completed": list(range(11000, 11020)),
}


def _with(base: dict[str, object], **over: object) -> dict[str, object]:
    return {**base, **over}


# -- exact hypergeometric table of the #1528 plan (section 3) --------------------------------


@pytest.mark.parametrize(
    ("lands", "mean", "sd", "low", "mid", "high"),
    [
        (27, 1.9091, 1.1417, 38.23, 60.23, 1.54),
        (36, 2.5455, 1.2332, 20.15, 74.03, 5.83),
        (38, 2.6869, 1.2467, 17.10, 75.51, 7.39),
        (40, 2.8283, 1.2579, 14.40, 76.39, 9.21),
    ],
)
def test_exact_hypergeometric_table_matches_the_1528_plan(
    lands: int, mean: float, sd: float, low: float, mid: float, high: float
) -> None:
    probs = cs.bin_probabilities(99, lands, 7, cs.DEFAULT_BINS)
    assert [round(100 * p, 2) for p in probs] == [low, mid, high]
    assert round(sum(probs), 12) == 1.0
    got_mean, got_sd = cs.hypergeometric_moments(99, lands, 7)
    assert (round(got_mean, 4), round(got_sd, 4)) == (mean, sd)


def test_bins_must_partition_the_hand() -> None:
    with pytest.raises(ValueError, match="partition"):
        cs.bin_probabilities(99, 36, 7, ((0, 1), (3, 4), (5, 7)))
    with pytest.raises(ValueError, match="partition"):
        cs.bin_probabilities(99, 36, 7, ((0, 1), (2, 4)))


def test_chi_square_survival_for_two_degrees_of_freedom() -> None:
    assert cs.chi2_sf_df2(0.0) == 1.0
    assert math.isclose(cs.chi2_sf_df2(1.580), 0.4538, abs_tol=5e-5)
    assert math.isclose(cs.chi2_sf_df2(5.991464547107979), 0.05, abs_tol=1e-9)


# -- analytic verdict -------------------------------------------------------------------------


def _counts(*bins: int) -> list[int]:
    """Land counts of the first hands: ``bins`` hands with 0-1, 2-4 and 5+ lands."""
    values = (1, 3, 5)
    return [v for v, n in zip(values, bins, strict=True) for _ in range(n)]


def test_analytic_reproduces_the_reported_b36_chi_square_and_passes_at_n_160() -> None:
    verdict = cs.analytic_verdict(
        land_counts=_counts(26, 125, 9), library=99, lands=36, alpha=cs.ANALYTIC_ALPHA
    )
    details = verdict["details"]
    assert isinstance(details, dict)
    assert verdict["state"] == cs.PASS
    assert details["n"] == 160
    assert math.isclose(float(details["chi2"]), 1.580, abs_tol=5e-4)
    assert math.isclose(float(details["p_value"]), 0.4538, abs_tol=5e-5)
    assert details["alpha_source"] == "alpha from plan A1"


def _details(verdict: dict[str, object]) -> dict[str, object]:
    details = verdict["details"]
    assert isinstance(details, dict)
    return details


def test_analytic_merges_adjacent_bins_with_a_small_expected_count_p27_at_n_80() -> None:
    """Lead amendment: n = 80, K = 27 expects 1.23 hands with 5+ lands; 5+ merges into 2-4 and
    the test runs on 0-1 / 2+ with df = 1 (never silently on the unreliable three bins)."""
    verdict = cs.analytic_verdict(
        land_counts=_counts(26, 51, 3), library=99, lands=27, alpha=cs.ANALYTIC_ALPHA
    )
    details = _details(verdict)
    assert verdict["state"] == cs.PASS
    assert details["bins_original"] == [[0, 1], [2, 4], [5, 7]]
    assert details["bins"] == [[0, 1], [2, 7]]
    assert details["df"] == 1
    assert details["merged"] is True
    assert details["observed"] == [26, 54]
    assert [round(float(e), 2) for e in details["expected"]] == [30.59, 49.41]
    assert min(float(e) for e in details["expected"]) >= 5.0
    chi2 = sum(
        (o - e) ** 2 / e for o, e in zip(details["observed"], details["expected"], strict=True)
    )
    assert math.isclose(float(details["chi2"]), chi2, abs_tol=5e-4)
    assert math.isclose(float(details["p_value"]), math.erfc(math.sqrt(chi2 / 2)), abs_tol=5e-5)
    assert details["alpha"] == 0.01 and details["alpha_source"] == "alpha from plan A1"
    assert "merged" in str(details["note"]) and "df 1" in str(details["note"])


def test_analytic_after_merging_still_fails_a_deliberately_shifted_sample() -> None:
    shifted = cs.analytic_verdict(land_counts=_counts(52, 28, 0), library=99, lands=27)
    assert shifted["state"] == cs.FAIL
    assert _details(shifted)["df"] == 1
    assert float(_details(shifted)["p_value"]) < cs.ANALYTIC_ALPHA


def test_analytic_n36_at_n_80_merges_the_top_bin_and_conforms() -> None:
    verdict = cs.analytic_verdict(land_counts=_counts(17, 61, 2), library=99, lands=36)
    details = _details(verdict)
    assert verdict["state"] == cs.PASS
    assert details["bins"] == [[0, 1], [2, 7]] and details["observed"] == [17, 63]


def test_analytic_merges_the_low_bin_next_when_the_merged_bin_is_still_small() -> None:
    """K = 40 and n = 30 expect 4.3 / 22.9 / 2.8 hands: 5+ merges into 2-4 (25.7), then 0-1
    (4.3) merges too, which leaves one bin and no test."""
    verdict = cs.analytic_verdict(land_counts=_counts(4, 24, 2), library=99, lands=40)
    assert verdict["state"] == cs.UNKNOWN
    details = _details(verdict)
    assert details["bins"] == [[0, 7]] and details["df"] == 0
    assert "p_value" not in details


def test_analytic_with_every_expected_count_small_is_unknown_never_pass() -> None:
    for n in (3, 8):
        verdict = cs.analytic_verdict(land_counts=_counts(1, n - 2, 1), library=99, lands=36)
        assert verdict["state"] == cs.UNKNOWN, n
        assert "fewer than 2 bins" in str(verdict["reason"])


def test_analytic_keeps_three_bins_when_every_expected_count_is_large() -> None:
    details = _details(cs.analytic_verdict(land_counts=_counts(26, 125, 9), library=99, lands=36))
    assert details["merged"] is False and details["df"] == 2
    assert details["bins"] == details["bins_original"]


def test_chi_square_survival_for_one_degree_of_freedom() -> None:
    assert math.isclose(cs.chi2_sf(3.841458820694124, 1), 0.05, abs_tol=1e-9)
    assert cs.chi2_sf(0.0, 1) == 1.0
    assert cs.chi2_sf(1.580, 2) == cs.chi2_sf_df2(1.580)
    with pytest.raises(ValueError, match="degrees"):
        cs.chi2_sf(1.0, 3)


def test_the_analytic_method_note_is_part_of_the_report_criteria() -> None:
    note = cs.analytic_method_note()
    assert "alpha 0.01 (alpha from plan A1)" in note
    assert "adjacent bins" in note and "df = bins - 1" in note


def test_analytic_fails_when_the_hands_contradict_the_exact_distribution() -> None:
    verdict = cs.analytic_verdict(
        land_counts=_counts(60, 100, 0), library=99, lands=36, alpha=cs.ANALYTIC_ALPHA
    )
    assert verdict["state"] == cs.FAIL


def test_analytic_without_a_hand_or_without_a_land_count_is_unknown() -> None:
    assert cs.analytic_verdict(land_counts=[], library=99, lands=36)["state"] == cs.UNKNOWN
    assert cs.analytic_verdict(land_counts=[2, 3], library=99, lands=None)["state"] == cs.UNKNOWN
    assert cs.analytic_verdict(land_counts=[2, 3], library=0, lands=36)["state"] == cs.UNKNOWN


# -- negative control -------------------------------------------------------------------------


def test_negative_control_n36_zero_spread_passes_and_reports_the_discordant_count() -> None:
    verdict = cs.negative_verdict(N36)
    assert verdict["state"] == cs.PASS
    details = verdict["details"]
    assert isinstance(details, dict)
    assert details["discordant_pairs"] == 0
    assert details["pairs_completed"] == 80


def test_negative_control_with_an_interval_around_zero_passes() -> None:
    result = _with(N36, difference_ci95_pp=[-4.0, 3.0], difference_pp=-0.5, tied_pairs=70)
    assert cs.negative_verdict(result)["state"] == cs.PASS


@pytest.mark.parametrize("ci", [[1.0, 9.0], [-9.0, -1.0]])
def test_negative_control_with_an_interval_excluding_zero_fails(ci: list[float]) -> None:
    result = _with(N36, difference_ci95_pp=ci, difference_pp=sum(ci) / 2, tied_pairs=60)
    assert cs.negative_verdict(result)["state"] == cs.FAIL


def test_negative_control_zero_spread_with_a_nonzero_shift_fails() -> None:
    result = _with(N36, difference_pp=5.0, tied_pairs=0)
    assert cs.negative_verdict(result)["state"] == cs.FAIL


def test_negative_control_with_too_few_seed_clusters_or_no_estimate_is_unknown() -> None:
    assert cs.negative_verdict(_with(N36, seeds_completed=[10000]))["state"] == cs.UNKNOWN
    assert cs.negative_verdict(_with(N36, difference_pp=None))["state"] == cs.UNKNOWN
    assert cs.negative_verdict({})["state"] == cs.UNKNOWN


# -- positive control -------------------------------------------------------------------------


def test_positive_control_p27_at_80_pairs_is_fail_closed_with_the_detection_limit() -> None:
    verdict = cs.positive_verdict(P27, "variant_worse")
    assert verdict["state"] == cs.FAIL_CLOSED
    details = verdict["details"]
    assert isinstance(details, dict)
    assert details["detectable_difference_pp"] == 16.162
    assert "16.162" in str(verdict["reason"])


def test_positive_control_passes_on_the_declared_sign_only() -> None:
    worse = _with(P27, difference_pp=-12.0, difference_ci95_pp=[-20.0, -4.0])
    assert cs.positive_verdict(worse, "variant_worse")["state"] == cs.PASS
    better = _with(P27, difference_pp=12.0, difference_ci95_pp=[4.0, 20.0])
    assert cs.positive_verdict(better, "variant_better")["state"] == cs.PASS


def test_positive_control_with_the_wrong_sign_fails_and_a_touching_zero_is_not_a_pass() -> None:
    better = _with(P27, difference_pp=12.0, difference_ci95_pp=[4.0, 20.0])
    assert cs.positive_verdict(better, "variant_worse")["state"] == cs.FAIL
    touching = _with(P27, difference_ci95_pp=[-9.0, 0.0])
    assert cs.positive_verdict(touching, "variant_worse")["state"] == cs.FAIL_CLOSED


def test_positive_control_without_an_interval_or_with_an_unknown_direction_is_unknown() -> None:
    assert cs.positive_verdict(_with(P27, difference_ci95_pp=None), "variant_worse")["state"] == (
        cs.UNKNOWN
    )
    assert cs.positive_verdict(P27, "sideways")["state"] == cs.UNKNOWN
    assert cs.positive_verdict({}, "variant_worse")["state"] == cs.UNKNOWN


# -- the named UNKNOWN constants --------------------------------------------------------------


def test_not_derivable_criteria_are_named_constants_set_to_none() -> None:
    assert cs.NEGATIVE_DELTA_BOUND_PP is None
    assert cs.POSITIVE_CONTRAST_TOLERANCE_PP is None
    assert cs.MIN_HANDS is None
    assert cs.MULTIPLICITY_CORRECTION is None
    assert cs.unapplied_criteria() == [
        "MIN_HANDS",
        "MULTIPLICITY_CORRECTION",
        "NEGATIVE_DELTA_BOUND_PP",
        "POSITIVE_CONTRAST_TOLERANCE_PP",
    ]
    assert cs.ANALYTIC_ALPHA == 0.01
    assert cs.MIN_EXPECTED_BIN_COUNT == 5.0


# -- gate truth table -------------------------------------------------------------------------

ALL_STATES = (
    cs.PENDING,
    cs.RUNNING,
    cs.PASS,
    cs.FAIL,
    cs.FAIL_CLOSED,
    cs.NOT_RUN,
    cs.UNKNOWN,
)


def test_gate_passes_only_when_every_control_passes() -> None:
    pairs = list(itertools.product(ALL_STATES, repeat=2))
    assert len(pairs) == len(ALL_STATES) ** 2
    for pair in pairs:
        gate = cs.fold_gate(dict(zip(("a", "b"), pair, strict=True)))
        assert (gate["state"] == cs.PASS) == (pair == (cs.PASS, cs.PASS)), pair


def test_gate_with_no_control_or_an_unrecognised_state_is_never_pass() -> None:
    assert cs.fold_gate({})["state"] == cs.UNKNOWN
    assert cs.fold_gate({"a": "PASSED"})["state"] == cs.UNKNOWN
    assert cs.fold_gate({"a": ""})["state"] == cs.UNKNOWN


@pytest.mark.parametrize("bad", [cs.FAIL, cs.FAIL_CLOSED])
def test_a_failed_control_closes_the_gate_whatever_the_others_say(bad: str) -> None:
    for other in ALL_STATES:
        gate = cs.fold_gate({"a": bad, "b": other})
        assert gate["state"] == cs.FAIL_CLOSED, other
        assert gate["blocking"] is True
        reasons = gate["reasons"]
        assert isinstance(reasons, list)
        assert any(r.startswith("a: ") for r in reasons)


@pytest.mark.parametrize("waiting", [cs.PENDING, cs.RUNNING, cs.NOT_RUN, cs.UNKNOWN])
def test_a_control_that_is_not_done_blocks_the_main_arms(waiting: str) -> None:
    gate = cs.fold_gate({"a": cs.PASS, "b": waiting})
    assert gate["state"] != cs.PASS
    assert gate["blocking"] is True


def test_gate_waiting_states_keep_their_name_in_the_priority_order() -> None:
    assert cs.fold_gate({"a": cs.RUNNING, "b": cs.PENDING})["state"] == cs.RUNNING
    assert cs.fold_gate({"a": cs.PENDING, "b": cs.NOT_RUN})["state"] == cs.PENDING
    assert cs.fold_gate({"a": cs.NOT_RUN, "b": cs.UNKNOWN})["state"] == cs.UNKNOWN


def test_gate_that_is_off_never_blocks_but_still_names_the_controls() -> None:
    gate = cs.fold_gate({"a": cs.FAIL_CLOSED, "b": cs.PASS}, gate_on=False)
    assert gate["blocking"] is False
    assert gate["state"] == cs.FAIL_CLOSED
    assert gate["mode_text"] == "gate off"
