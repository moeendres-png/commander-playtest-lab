"""Decision aid of a paired series (#2491): chance, expected loss, reading; unknown stays unknown."""

from __future__ import annotations

import json
import math
import random
from collections.abc import Sequence
from pathlib import Path

import pytest

from commander_lab.engine.rules.full_game_comparison import DifferenceInterval
from commander_lab.studio import decision_aid as decision_aid_module
from commander_lab.studio.decision_aid import MIN_SEEDS, decision_aid
from commander_lab.studio.paired_series import PairedSeriesManager
from tests.unit.test_paired_identity_2226 import _job_n
from tests.unit.test_studio_static_guards import STATIC, _node_json, _ui_helpers_prelude


def _result(differences: Sequence[float], **extra: object) -> dict[str, object]:
    pairs = [{"seed": 1 + i // 4, "difference": d} for i, d in enumerate(differences)]
    return {"pairs": pairs, "stop_reason": "BUDGET_EXHAUSTED", **extra}


def _spread(wins: int, losses: int, total: int) -> list[float]:
    values = [1.0] * wins + [-1.0] * losses + [0.0] * (total - wins - losses)
    random.Random(7).shuffle(values)
    return values


def test_figures_match_a_numeric_integration_of_the_stated_model() -> None:
    aid = decision_aid(_result(_spread(110, 80, 1000)))
    assert aid["available"] is True and aid["pairs"] == 1000 and aid["seeds"] == 250
    assert aid["observed_difference_pp"] == 3.0
    low, high = float(str(aid["ruled_out_below_pp"])), float(str(aid["ruled_out_above_pp"]))
    error = (high - low) / 2.0 / 1.9695  # t quantile at 249 degrees of freedom
    # posterior on a grid: prior N(0, 5) times likelihood N(3, error)
    grid = [i / 100.0 for i in range(-3000, 3001)]
    weight = [2.718281828 ** (-(d**2) / 50.0 - (d - 3.0) ** 2 / (2 * error**2)) for d in grid]
    total = sum(weight)
    better = sum(w for d, w in zip(grid, weight, strict=True) if d > 0) / total
    adopt = sum(w * -d for d, w in zip(grid, weight, strict=True) if d < 0) / total
    keep = sum(w * d for d, w in zip(grid, weight, strict=True) if d > 0) / total
    assert aid["chance_variant_better"] == pytest.approx(better, abs=2e-3)
    assert aid["expected_loss_adopt_pp"] == pytest.approx(adopt, abs=0.011)
    assert aid["expected_loss_keep_pp"] == pytest.approx(keep, abs=0.011)
    assert aid["reading"] == "adopt"


def test_swapping_the_arms_mirrors_every_figure() -> None:
    values = _spread(110, 80, 1000)
    a, b = decision_aid(_result(values)), decision_aid(_result([-v for v in values]))
    assert a["expected_loss_adopt_pp"] == b["expected_loss_keep_pp"]
    assert b["reading"] == "keep"
    assert float(str(a["chance_variant_better"])) + float(str(b["chance_variant_better"])) == (
        pytest.approx(1.0)
    )


def test_a_small_series_is_open_and_a_large_even_one_leaves_the_choice_free() -> None:
    assert decision_aid(_result(_spread(9, 8, 60)))["reading"] == "open"
    assert decision_aid(_result(_spread(400, 400, 8000)))["reading"] == "either"


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        (None, "kein Ergebnis"),
        (_result([]), "keine auswertbaren Paare"),
        ({"stop_reason": "BUDGET_EXHAUSTED"}, "keine auswertbaren Paare"),
        (_result(_spread(5, 5, 4 * (MIN_SEEDS - 1))), "Seeds"),
        (_result([0.0] * 80), "Streuung"),
        (_result(_spread(9, 2, 80), stop_reason="CENSORING_LIMIT"), "Zensierung"),
        (_result([*_spread(9, 2, 80), float("nan")]), "keine auswertbaren Paare"),
    ],
)
def test_what_cannot_be_computed_is_unknown_with_a_reason(
    result: dict[str, object] | None, reason: str
) -> None:
    aid = decision_aid(result)
    assert aid["available"] is False and reason in str(aid["reason"])
    for key in ("chance_variant_better", "expected_loss_adopt_pp", "reading_text"):
        assert aid[key] is None


def test_a_control_series_gives_no_deck_advice() -> None:
    aid = decision_aid(_result(_spread(110, 80, 1000)), purpose="control")
    assert aid["available"] is False and "Kontrollserie" in str(aid["reason"])


def test_a_stored_series_gets_the_aid_when_read_and_only_when_completed() -> None:
    result = _result(_spread(110, 80, 1000))
    raw: dict[str, object] = {"series_id": "s", "status": "completed", "result": result}
    normalize = PairedSeriesManager._normalize_disk_series
    assert normalize(raw)["decision_aid"] == decision_aid(result)
    control = normalize({**raw, "seed_plan": {"purpose": "control"}})["decision_aid"]
    assert isinstance(control, dict) and control["available"] is False
    assert "decision_aid" not in normalize({**raw, "status": "interrupted"})
    assert "decision_aid" not in raw


def test_page_shows_the_figures_with_the_model_and_the_reason_when_unknown() -> None:
    source = (STATIC / "paired.js").read_text(encoding="utf-8")
    body = (
        source[source.index("function renderDecisionAid(") : source.index("function fmtCiPp(")]
        + source[
            source.index("function fmtRatePct(") : source.index("async function loadPairedOptions(")
        ]
    )
    known = decision_aid(_result(_spread(110, 80, 1000)))
    unknown = decision_aid(_result([]))
    script = (
        "globalThis.document = {documentElement: {lang: 'de'}};"
        + _ui_helpers_prelude()
        # German mode: the slices below do not contain paired.js's two copy helpers
        + "const pairedCopy = (_english, german) => german; const pairedServer = (text) => text;"
        + body
        + "const h = (tag, attrs, ...kids) => kids.flat().filter(Boolean).join(' ');"
        + f"console.log(JSON.stringify([{json.dumps(known)}, {json.dumps(unknown)}, null]"
        + ".map((aid) => renderDecisionAid(h, aid))));"
    )
    shown = _node_json(script)
    assert isinstance(shown, list)
    assert str(known["reading_text"]) in shown[0] and "Annahme vor der Serie" in shown[0]
    assert "Kein Serienentscheid" in shown[0] and "250 Seeds" in shown[0]
    import re

    assert re.search(r"unter [+-]?\d+,\d{2} pp und über [+-]?\d+,\d{2} pp", shown[0])
    assert shown[1].endswith("Unbekannt: keine auswertbaren Paare.")
    assert shown[2] is None


def test_extreme_ratios_stay_finite_non_negative_and_symmetric(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pairs = _result([1.0] * 40)
    monkeypatch.setattr(
        decision_aid_module,
        "cluster_difference_stats",
        lambda _pairs: (DifferenceInterval(low=0.99, high=1.01), 0.01, 0.005),
    )
    pos = decision_aid(pairs)
    neg = decision_aid(_result([-1.0] * 40))
    assert pos["available"] is True and neg["available"] is True
    for key in ("expected_loss_adopt_pp", "expected_loss_keep_pp"):
        for res in (pos, neg):
            value = res[key]
            assert isinstance(value, float) and math.isfinite(value) and value >= 0.0
            assert math.copysign(1.0, value) == 1.0
    assert pos["expected_loss_adopt_pp"] == neg["expected_loss_keep_pp"]
    assert pos["expected_loss_keep_pp"] == neg["expected_loss_adopt_pp"]


@pytest.mark.parametrize("bad_error", [None, 0.0, -0.1, float("nan"), float("inf"), 1e-200, 1e155])
def test_non_finite_or_non_positive_error_is_unknown(
    monkeypatch: pytest.MonkeyPatch, bad_error: float | None
) -> None:
    monkeypatch.setattr(
        decision_aid_module,
        "cluster_difference_stats",
        lambda _pairs: (DifferenceInterval(low=-0.1, high=0.1), 0.1, bad_error),
    )
    aid = decision_aid(_result(_spread(10, 5, 40)))
    assert aid["available"] is False and "Streuung" in str(aid["reason"])


def test_out_of_range_difference_is_unknown() -> None:
    aid = decision_aid(_result([*_spread(10, 5, 40), 1.5]))
    assert aid["available"] is False and "keine auswertbaren Paare" in str(aid["reason"])


def test_tiny_negative_values_never_emit_negative_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        decision_aid_module,
        "cluster_difference_stats",
        lambda _pairs: (DifferenceInterval(low=-1e-5, high=-1e-5), 0.0, 0.01),
    )
    aid = decision_aid(_result([-1e-5] * 40))
    assert aid["available"] is True
    for key in (
        "chance_variant_better",
        "expected_loss_adopt_pp",
        "expected_loss_keep_pp",
        "observed_difference_pp",
        "expected_difference_pp",
        "ruled_out_above_pp",
        "ruled_out_below_pp",
    ):
        value = aid[key]
        assert isinstance(value, float) and math.copysign(1.0, value) == 1.0


def test_live_payload_includes_decision_aid_only_when_completed(tmp_path: Path) -> None:
    job = _job_n(tmp_path, 4, 80)
    result = _result(_spread(10, 5, 80))
    job.result = result  # type: ignore[assignment]
    for status in ("running", "cancelled", "interrupted", "failed"):
        job.status = status
        assert "decision_aid" not in job._serialize_payload(live=True)
    job.status = "completed"
    assert job._serialize_payload(live=True)["decision_aid"] == decision_aid(result)
