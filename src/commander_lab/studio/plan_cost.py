"""Cost table of the SIMULATE paired plan form, before the start (#1920, SIMULATE B2).

For a true effect of 2, 3, 5 and 8 pp the table names the pairs a series needs and, when a paired
throughput is measured, the time. It is **planning arithmetic** on the assumptions the plan box
already uses (pair sd, Student-t at seeds - 1 degrees of freedom, design effect of the seat
rotation), labelled as a plan and never as a measurement. Every row is a **planning band**
(``pairs_needed_low`` .. ``pairs_needed_high``, the design-effect band of the plan box), not a
median and not a quantile of the pairs until a decision: that would need a simulation of the
sequential stopping rule, and is not built (UNKNOWN).

Throughput: only a measured paired rate may give a time. While none exists
(``PAIRED_MEASURED_THROUGHPUT`` is ``None``) the basis reads exactly ``Paired: ungemessen`` and no
time is computed; no rate is assumed or borrowed from a batch series here.

``below_detection_limit`` is display data only: it never blocks the start, it is returned in the
plan JSON so a later gate (#1927) can read it. Results stay ``SIMULATED_RESULT``, tier-list
weight 0. This module is a leaf: it imports nothing from ``paired_series``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from commander_lab.engine.rules.full_game_comparison import pairs_needed

from .store import DataClass

#: The true effects of the cost table, in percentage points.
COST_TABLE_EFFECTS_PP: tuple[float, ...] = (2.0, 3.0, 5.0, 8.0)
#: Exactly the text of the throughput basis while no paired rate is measured.
THROUGHPUT_UNMEASURED = "Paired: ungemessen"
BAND_LABEL = "Planungsband, kein Median"
#: Every pair plays two games (base arm and variant arm).
GAMES_PER_PAIR = 2


@dataclass(frozen=True)
class MeasuredThroughput:
    """A paired-series throughput measured by the Studio, with where it comes from."""

    games_per_hour: float
    source: str


#: ``None`` until the Studio has measured a paired series throughput (the 541 games/hour of #1251
#: belong to a whole batch series, not to a paired one). Set here and nowhere else.
PAIRED_MEASURED_THROUGHPUT: MeasuredThroughput | None = None


def _pairs_for_effect(effect_pp: float, sd: float, detectable: Callable[[int], float]) -> int:
    """Smallest pair count whose planned detectable difference (Student-t) is <= the effect."""
    effect = effect_pp / 100.0
    needed = pairs_needed(effect, sd)  # normal quantiles: a lower bound
    while detectable(needed) > effect:
        needed += 1
    return needed


def _minutes(pairs: int, games_per_hour: float | None) -> float | None:
    if games_per_hour is None:
        return None
    return round(pairs * GAMES_PER_PAIR * 60.0 / games_per_hour, 1)


def plan_cost_table(
    *,
    budget_pairs: int,
    target_pp: float,
    seats_per_seed: int,
    sd: float,
    design_effect: float,
    detectable: Callable[[int], float],
    measured_throughput: MeasuredThroughput | None = None,
) -> dict[str, object]:
    """The cost table and the detection-limit flag of one plan.

    ``detectable(pairs)`` is the plan box's detectable difference as a fraction (the formula of
    ``paired_series._planned_detectable`` at the plan's seats per seed and pair sd);
    ``design_effect`` is the rotation's ``1 + (m - 1) * 0.25``. ``below_detection_limit`` is true
    when ``budget_pairs`` is below the upper end of the planning band for ``target_pp``
    (fail-closed: the design-effect end counts).
    """
    candidate = (
        measured_throughput if measured_throughput is not None else PAIRED_MEASURED_THROUGHPUT
    )
    if (
        candidate is not None
        and isinstance(candidate.games_per_hour, int | float)
        and not isinstance(candidate.games_per_hour, bool)
        and math.isfinite(candidate.games_per_hour)
        and candidate.games_per_hour > 0.0
        and isinstance(candidate.source, str)
        and bool(candidate.source.strip())
    ):
        measured: MeasuredThroughput | None = candidate
    else:
        measured = None
    rate = float(measured.games_per_hour) if measured is not None else None
    budget = max(2, int(budget_pairs))
    seats = max(1, int(seats_per_seed))

    def band(effect_pp: float) -> tuple[int, int]:
        low = _pairs_for_effect(effect_pp, sd, detectable)
        return low, math.ceil(low * design_effect)

    rows: list[dict[str, object]] = []
    for effect_pp in COST_TABLE_EFFECTS_PP:
        low, high = band(effect_pp)
        rows.append(
            {
                "effect_pp": effect_pp,
                "pairs_needed_low": low,
                "pairs_needed_high": high,
                "games_low": low * GAMES_PER_PAIR,
                "games_high": high * GAMES_PER_PAIR,
                "minutes_low": _minutes(low, rate),
                "minutes_high": _minutes(high, rate),
            }
        )
    target_low, target_high = band(float(target_pp))
    seeds = max(1, math.ceil(budget / seats))
    # one seed: no spread between seeds, the evaluation gives no interval either (unknown)
    budget_low = detectable(budget) * 100.0 if seeds >= 2 else None
    return {
        "kind": "PLAN",
        "is_plan_not_measurement": True,
        "data_class": DataClass.SIMULATED_RESULT.value,
        "tier_list_weight": 0,
        "band_label": BAND_LABEL,
        "band_note": (
            "Untere Grenze: Student-t bei Seeds - 1 Freiheitsgraden; obere Grenze: mal "
            "Design-Effekt der Sitzrotation. Keine Verteilung bis zur Entscheidung."
        ),
        "assumptions": {
            "confidence": 0.95,
            "power": 0.80,
            "pair_sd": sd,
            "design_effect": round(design_effect, 4),
            "seats_per_seed": seats,
            "n_measurements": 0,
        },
        "throughput": {
            "basis": (
                THROUGHPUT_UNMEASURED
                if measured is None
                else f"gemessen: {measured.games_per_hour:g} Partien/h ({measured.source})"
            ),
            "measured": measured is not None,
            "games_per_hour": rate,
            "games_per_pair": GAMES_PER_PAIR,
        },
        "rows": rows,
        "budget_pairs": budget,
        "target_pp": float(target_pp),
        "target_pairs_needed_low": target_low,
        "target_pairs_needed_high": target_high,
        "budget_detectable_pp_low": None if budget_low is None else round(budget_low, 1),
        "budget_detectable_pp_high": (
            None if budget_low is None else round(budget_low * math.sqrt(design_effect), 1)
        ),
        "below_detection_limit": budget < target_high or seeds < 2,
    }
