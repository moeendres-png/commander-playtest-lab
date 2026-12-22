"""Stop design of a paired series (#2490): exact look levels, futility, sequential p-value."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from statistics import NormalDist

import pytest

from commander_lab.engine.rules.full_game_comparison import sequential_look_alphas
from commander_lab.studio import look_design, maturity, paired_series
from commander_lab.studio.look_design import (
    EXACT,
    FUTILITY_STOP,
    LEGACY_DESIGN,
    LookDesign,
    design_from,
    exact_design,
    exact_levels,
    futility_power,
    look_levels,
    sequential_p_value,
)
from commander_lab.studio.paired_comparison import PairedComparison, run_comparison_series
from tests.unit.test_studio_paired_comparison import BASE, VARIANT, _ScriptedPlayer
from tests.unit.test_studio_paired_comparison import _variant_sweeps as _sweep

_N = NormalDist()
TEN = tuple(range(100, 1001, 100))


def _z(level: float) -> float:
    return _N.inv_cdf(1.0 - level / 2.0)


@pytest.mark.parametrize(
    ("looks", "published"),
    [
        (4, [4.3326, 2.9631, 2.3590, 2.0141]),
        (5, [4.8769, 3.3569, 2.6803, 2.2898, 2.0310]),
    ],
)
def test_exact_levels_match_the_published_boundaries(looks: int, published: list[float]) -> None:
    # Lan-DeMets O'Brien-Fleming type bounds, two-sided 5 % spent as 2.5 % per side
    # (Reboussin, DeMets, Kim and Lan; the usual reference table), equally spaced looks.
    q = _N.inv_cdf(1.0 - 0.05 / 4.0)
    spent = tuple(2.0 * math.erfc(q / math.sqrt(2.0 * k / looks)) for k in range(1, looks + 1))
    levels = exact_levels(spent, tuple(range(1, looks + 1)))
    assert [_z(level) for level in levels] == pytest.approx(published, abs=2e-3)


def test_exact_levels_use_the_same_spending_and_are_never_stricter_than_the_union() -> None:
    union = sequential_look_alphas(0.05, TEN)
    exact = look_levels(LookDesign(EXACT), 0.05, TEN)
    assert look_levels(LEGACY_DESIGN, 0.05, TEN) == union
    assert all(new >= old * (1 - 1e-6) for new, old in zip(exact, union, strict=True))
    assert _z(exact[-1]) == pytest.approx(2.122, abs=1e-3)  # union: 2.537
    assert _z(union[-1]) == pytest.approx(2.537, abs=1e-3)
    assert look_levels(LookDesign(EXACT), 0.05, (7,)) == pytest.approx((0.05,))


def _error_rate(levels: tuple[float, ...], counts: tuple[int, ...], paths: int) -> float:
    rng = random.Random(2490)
    bounds = [_z(level) if level > 1e-15 else 99.0 for level in levels]
    crossed = 0
    for _ in range(paths):
        total, before = 0.0, 0
        for count, bound in zip(counts, bounds, strict=True):
            total += rng.gauss(0.0, math.sqrt(count - before))
            before = count
            if abs(total) > bound * math.sqrt(count):
                crossed += 1
                break
    return crossed / paths


def test_simulated_error_rate_is_the_nominal_level() -> None:
    # 20,000 paths: standard error 0.15 percentage points at 5 %
    counts = (4, 8, 12, 20, 30, 40)
    exact = _error_rate(look_levels(LookDesign(EXACT), 0.05, counts), counts, 20_000)
    union = _error_rate(sequential_look_alphas(0.05, counts), counts, 20_000)
    assert exact == pytest.approx(0.05, abs=0.006)
    assert union < 0.040  # the old bound left the level unused


def test_many_looks_keep_the_spending_and_stay_quick_enough_for_a_page() -> None:
    counts = tuple(range(4, 1001, 4))
    levels = look_levels(LookDesign(EXACT), 0.05, counts)
    assert _error_rate(levels, counts, 4000) == pytest.approx(0.05, abs=0.012)
    # the levels do not depend on the grid: a much finer one gives the same numbers
    coarse = look_levels(LookDesign(EXACT), 0.05, counts[:60])
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(look_design, "_GRID_STEP", 0.03)
        patch.setattr(look_design, "_GAP_STEP", 0.12)
        look_design.exact_levels.cache_clear()
        fine = look_levels(LookDesign(EXACT), 0.05, counts[:60])
    look_design.exact_levels.cache_clear()
    assert coarse == pytest.approx(fine, rel=1e-4)


def test_design_round_trip_and_unknown_designs_are_refused() -> None:
    design = exact_design(3.2)
    assert design.futility_effect_pp == 5.0  # never protects less than 5 pp
    assert design_from(json.loads(json.dumps(design.to_dict()))) == design
    assert design_from(None) == LEGACY_DESIGN  # a series stored before #2490
    changed = design.to_dict()
    changed["futility"] = {**changed["futility"], "power_below": 0.9}  # type: ignore[dict-item]
    for bad in ({"id": "obf_v9"}, "obf", {"id": EXACT, "futility": {}}, changed):
        with pytest.raises(ValueError, match="unknown"):
            design_from(bad)
    with pytest.raises(ValueError, match="positive"):
        exact_design(0.0)


def test_futility_power_applies_only_with_enough_seeds_share_and_spread() -> None:
    def power(**change: object) -> float | None:
        values: dict[str, object] = {
            "difference": 0.0,
            "standard_error": 0.02,
            "threshold": 0.0,
            "pairs": 500,
            "budget": 1000,
            "seeds": 125,
            "final_level": 0.034,
        }
        return futility_power(exact_design(5.0), **{**values, **change})  # type: ignore[arg-type]

    # By hand: final se = 0.02 * sqrt(0.5) = 0.014142, bound 2.13 * se = 0.03015, mean of the end
    # 0.025, spread 0.014142 * sqrt(0.5) = 0.01: P(Z > 0.515) = 0.303.
    assert power() == pytest.approx(0.303, abs=0.01)
    assert (power(difference=-0.02) or 0) == pytest.approx(power(difference=0.02) or 1)
    assert (power(difference=0.05) or 0) > 0.95
    assert power(seeds=4) is None
    assert power(pairs=200) is None
    assert power(pairs=1000) is None
    assert power(standard_error=0.0) is None
    assert power(difference=None) is None
    # the distance counts from the threshold of the question
    assert power(difference=0.03, threshold=0.03) == pytest.approx(power() or 0)
    assert futility_power(
        LEGACY_DESIGN,
        difference=0.0,
        standard_error=0.02,
        threshold=0.0,
        pairs=500,
        budget=1000,
        seeds=125,
        final_level=0.034,
    ) is None  # fmt: skip


def _even(arm: str, seed: int, seat: int) -> int:
    variant_won = seed % 2 == 0
    return seat if (arm == "variant") == variant_won else (seat + 1) % 3


def _series(
    folder: Path, winner: object, design: LookDesign, budget: int = 200
) -> PairedComparison:
    return run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, budget + 1)),
        tested_seats=[0],
        budget_pairs=budget,
        look_every_pairs=20,
        play=_ScriptedPlayer(folder, winner),  # type: ignore[arg-type]
        look_design=design,
    )


def test_an_even_series_ends_early_as_undecided_never_as_no_difference(tmp_path: Path) -> None:
    # every pair is discordant, alternating: difference 0, pair sd 1
    result = _series(tmp_path / "new", _even, exact_design(10.0))
    assert result["status"] == "NOT_DECIDED" and result["answer"] is None
    assert result["stop_reason"] == FUTILITY_STOP
    assert 50 <= result["pairs_played"] < 200
    design = result["look_design"]
    assert design["id"] == EXACT and design["look_counts"] == list(range(20, 201, 20))
    assert float(str(design["futility_power"])) < 0.2
    assert "exact boundaries" in result["question"]["method"]

    old = _series(tmp_path / "old", _even, LEGACY_DESIGN)
    assert old["stop_reason"] == "BUDGET_EXHAUSTED" and old["pairs_played"] == 200
    assert "look_design" not in old and "exact boundaries" not in old["question"]["method"]

    control = _series(tmp_path / "ctl", _even, LookDesign(EXACT))
    assert control["stop_reason"] == "BUDGET_EXHAUSTED" and control["pairs_played"] == 200


def test_a_clear_difference_is_decided_not_ended_as_futile(tmp_path: Path) -> None:
    result = _series(tmp_path, _sweep, exact_design(10.0))
    assert result["status"] == "DECIDED" and result["answer"] == "ABOVE"


def test_current_design_protects_the_planned_difference_and_controls_play_on() -> None:
    small = paired_series.current_look_design(40, seats_per_seed=4, table_size=4, purpose="x")
    large = paired_series.current_look_design(1000, seats_per_seed=4, table_size=4, purpose="x")
    assert small.design_id == large.design_id == EXACT
    assert small.futility_effect_pp is not None and small.futility_effect_pp > 25.0
    assert large.futility_effect_pp == pytest.approx(5.6, abs=0.1)
    control = paired_series.current_look_design(
        1000, seats_per_seed=4, table_size=4, purpose="control"
    )
    assert control == LookDesign(EXACT, None)


def test_sequential_p_value_is_the_level_at_which_the_look_still_decides() -> None:
    levels = look_levels(LookDesign(EXACT), 0.05, TEN)
    for look in (3, 7, 10):
        assert sequential_p_value(levels[look - 1], look, TEN) == pytest.approx(0.05, rel=5e-3)
    assert sequential_p_value(0.04, 10, TEN) > 0.05 > sequential_p_value(0.03, 10, TEN)
    assert sequential_p_value(0.01, 3, TEN) > sequential_p_value(0.01, 10, TEN) > 0.01
    assert sequential_p_value(1.0, 10, TEN) == 1.0
    assert sequential_p_value(0.0, 10, TEN) < 1e-6
    assert sequential_p_value(0.03, 1, (40,)) == pytest.approx(0.03, rel=5e-3)
    with pytest.raises(ValueError, match="planned looks"):
        sequential_p_value(0.03, 11, TEN)


def test_maturity_reads_exact_series_at_the_nominal_level_with_the_sequential_p() -> None:
    pairs = [
        {"seed": s, "difference": 1.0 if s % 10 < 6 else -1.0} for s in range(1, 101)
    ]  # 60 : 40 or so
    result: dict[str, object] = {
        "pairs": pairs,
        "looks_used": 5,
        "decision_alpha": 0.0004,
        "question": {"significance_level": 0.05},
    }
    old = maturity.verdict_basis("s", result)
    result["look_design"] = {"id": EXACT, "look_counts": [20, 40, 60, 80, 100]}
    new = maturity.verdict_basis("s", result)
    assert old is not None and new is not None
    assert new.effective_p_value is not None and old.effective_p_value is not None
    assert new.effective_p_value > old.effective_p_value  # five looks are paid for
    assert maturity._decision_level(result) == 0.05
    # a design that does not name its looks gives no level: not evaluable, never the plain test
    for broken in ([], [20, 20], ["x"], None, [20, 40]):
        result["look_design"] = {"id": EXACT, "look_counts": broken}
        assert maturity._decision_level(result) is None
    del result["look_design"]
    assert maturity._decision_level(result) == 0.0004
