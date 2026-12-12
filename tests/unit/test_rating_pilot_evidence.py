"""Synthetic reliability measurements, never release or model-run evidence."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from scripts.analysis.rating_pilot_evidence import evaluate_reliability

FAMILIES = ("A", "B", "C")
START = datetime(2026, 12, 10, 12, tzinfo=UTC)


def _panel():
    return {family: {f"candidate-{i:02}": (i % 21) * 5 for i in range(48)} for family in FAMILIES}


def _retest(panel, age=timedelta(hours=24)):
    return {
        family: (START, START + age, dict(list(panel[family].items())[:12])) for family in FAMILIES
    }


def test_exact_24_hours_and_identical_varied_scores_pass_reliability():
    panel = _panel()
    result = evaluate_reliability(panel, _retest(panel))
    for key in (
        "complete_numeric_triads",
        "icc_2_1",
        "pair_median",
        "pair_ge15",
        "retest_timing",
        "retest_median",
        "retest_within_10",
    ):
        assert result["checks"][key] == "PASS"
    assert result["reliability_pass"] is True
    assert "production_release" not in result


def test_short_retest_never_receives_timing_pass():
    panel = _panel()
    retest = _retest(panel)
    family = "B"
    initial, _, values = retest[family]
    retest[family] = (initial, initial + timedelta(hours=23, minutes=59, seconds=59), values)
    result = evaluate_reliability(panel, retest)
    assert result["checks"]["retest_timing"] == "FAIL"
    assert result["reliability_pass"] is False


def test_complete_triads_threshold_is_44_of_48():
    panel = _panel()
    retest = _retest(panel)
    for i in range(44, 48):
        panel["A"][f"candidate-{i:02}"] = None
    assert evaluate_reliability(panel, retest)["checks"]["complete_numeric_triads"] == "PASS"
    panel["A"]["candidate-43"] = None
    result = evaluate_reliability(panel, retest)
    assert result["checks"]["complete_numeric_triads"] == "FAIL"
    assert result["reliability_pass"] is False


def test_incomplete_retest_median_unverified_and_missing_never_counts_as_within_ten():
    panel = _panel()
    retest = _retest(panel)
    retest["A"][2]["candidate-00"] = None
    result = evaluate_reliability(panel, retest)
    assert result["checks"]["retest_median"] == "UNVERIFIED"
    assert result["reliability_pass"] is False
    for i in range(1, 12):
        retest["A"][2][f"candidate-{i:02}"] = None
    result = evaluate_reliability(panel, retest)
    assert result["checks"]["retest_within_10"] != "PASS"
    assert result["checks"]["retest_median"] == "UNVERIFIED"


def test_constant_scores_have_undefined_icc_not_pass():
    panel = {family: {f"candidate-{i:02}": 50 for i in range(48)} for family in FAMILIES}
    result = evaluate_reliability(panel, _retest(panel))
    assert result["checks"]["icc_2_1"] == "UNVERIFIED"
    assert result["reliability_pass"] is False


def test_large_panel_and_retest_disagreement_never_passes_reliability():
    panel = _panel()
    retest = _retest(panel)
    panel["B"] = {key: 100 - score for key, score in panel["B"].items()}
    retest["A"][2].update({key: 100 - score for key, score in retest["A"][2].items()})
    result = evaluate_reliability(panel, retest)
    assert result["checks"]["pair_ge15"] == "FAIL"
    assert result["checks"]["retest_within_10"] == "FAIL"
    assert result["reliability_pass"] is False


@pytest.mark.parametrize(
    "damage",
    (
        "roster",
        "missing_candidate",
        "wrong_retest_keys",
        "bool_score",
        "off_grid",
        "naive_time",
        "reversed_time",
    ),
)
def test_malformed_input_is_rejected(damage):
    panel = _panel()
    retest = _retest(panel)
    if damage == "roster":
        panel["D"] = panel.pop("C")
    elif damage == "missing_candidate":
        panel["B"].pop("candidate-47")
    elif damage == "wrong_retest_keys":
        retest["A"][2].pop("candidate-00")
        retest["A"][2]["not-a-candidate"] = 50
    elif damage == "bool_score":
        panel["A"]["candidate-00"] = True
    elif damage == "off_grid":
        panel["A"]["candidate-00"] = 3
    elif damage == "naive_time":
        retest["A"] = (START.replace(tzinfo=None), START + timedelta(days=1), retest["A"][2])
    else:
        retest["A"] = (START, START - timedelta(seconds=1), retest["A"][2])
    with pytest.raises(ValueError) as error:
        evaluate_reliability(panel, retest)
    assert (
        str(error.value)
        == {
            "roster": "the panel and retest must both have family slots A, B and C",
            "missing_candidate": "expected exactly 48 sampled identities",
            "wrong_retest_keys": "retest includes an identity outside the panel sample",
            "bool_score": "a response must be null or a score on the 5-point raster",
            "off_grid": "a response must be null or a score on the 5-point raster",
            "naive_time": "timestamps must be recorded in UTC",
            "reversed_time": "retest starts before the initial session completed",
        }[damage]
    )
