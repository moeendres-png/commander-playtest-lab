"""When a paired series may stop: the levels of its planned looks and the futility rule (#2490).

A series looks at its pairs at fixed counts and may decide at each look. Two designs exist:

* ``obf_union_v1`` (every series written before #2490): the O'Brien-Fleming type alpha spending of
  ``full_game_comparison.sequential_look_alphas``; a look may use only its own increment (a union
  bound). It holds the level but wastes about half of it, because the looks share most pairs.
* ``obf_exact_v1`` (new series): the same spending function, but the level of a look is solved
  from the joint distribution of the looks (recursive integration, Armitage, McPherson and Rowe
  1969; Lan and DeMets 1983), so that the chance of a false decision up to a look is exactly what
  the function has spent by then. It assumes what the t interval of a look already assumes: a
  mean of independent seed clusters, whose increments are independent and nearly normal. With few
  seeds that is only roughly true: simulated with a look at every seed, 5 or 10 seeds gave up to
  5.8 % false decisions at a nominal 5 % for normal differences and 4.9 to 5.3 % for win/loss ones.

``obf_exact_v1`` also names a **futility rule**. A look that did not decide ends the series when
the chance to decide by the end of the budget is below ``FUTILITY_POWER`` for a true difference of
``futility_effect_pp`` in either direction from the threshold. The rule is non-binding: the levels
do not count on it, so it can only prevent decisions, never add one. A series that ends this way is
``NOT_DECIDED``; it never says that there is no difference.

The design is written into the plan before the first game. A stored series without one is
``obf_union_v1`` and keeps it when it is resumed or read. An unknown design is refused.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from statistics import NormalDist

from commander_lab.engine.rules.full_game_comparison import (
    sequential_look_alphas,
    student_t_quantile,
)

UNION = "obf_union_v1"
EXACT = "obf_exact_v1"
#: A look ends the series as futile below this chance to decide by the end of the budget.
FUTILITY_POWER = 0.20
#: No futility stop before this share of the budget, or on fewer seeds: the spread is unknown.
FUTILITY_MIN_SHARE = 0.25
FUTILITY_MIN_SEEDS = 5
#: The smallest difference the futility rule protects, however large the budget is.
FUTILITY_MIN_EFFECT_PP = 5.0
FUTILITY_STOP = "FUTILITY"

_NORMAL = NormalDist()
_TINY = 1e-300
#: A look that spends less than this has no usable boundary; it cannot decide.
_NEGLIGIBLE = 1e-12
_GRID_STEP = 0.1  # in standard deviations of the statistic at a look
_GAP_STEP = 0.3  # in standard deviations of the increment to the next look
_REACH = 8.0
_TOLERANCE = 1e-7
_SEARCH_STEPS = 60


@dataclass(frozen=True)
class LookDesign:
    design_id: str = UNION
    futility_effect_pp: float | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.design_id,
            "futility": (
                None
                if self.futility_effect_pp is None
                else {
                    "effect_pp": self.futility_effect_pp,
                    "power_below": FUTILITY_POWER,
                    "min_budget_share": FUTILITY_MIN_SHARE,
                    "min_seeds": FUTILITY_MIN_SEEDS,
                    "binding": False,
                }
            ),
        }


LEGACY_DESIGN = LookDesign()


def exact_design(detectable_pp: float) -> LookDesign:
    """The design of a new series whose budget is planned to detect ``detectable_pp``."""
    if not math.isfinite(detectable_pp) or detectable_pp <= 0.0:
        raise ValueError("detectable_pp must be positive")
    return LookDesign(EXACT, round(max(FUTILITY_MIN_EFFECT_PP, detectable_pp), 1))


def design_from(raw: object) -> LookDesign:
    """The design a stored plan names; a plan without one is the old union design."""
    if raw is None:
        return LEGACY_DESIGN
    if not isinstance(raw, Mapping) or raw.get("id") not in (UNION, EXACT):
        raise ValueError(f"unknown look design: {raw!r}")
    futility = raw.get("futility")
    if futility is None:
        return LookDesign(str(raw["id"]))
    effect = futility.get("effect_pp") if isinstance(futility, Mapping) else None
    if isinstance(effect, bool) or not isinstance(effect, int | float) or not effect > 0:
        raise ValueError(f"unknown futility rule: {futility!r}")
    design = LookDesign(str(raw["id"]), float(effect))
    if design.to_dict()["futility"] != dict(futility):
        # recorded with other constants than this version applies: never a silent change
        raise ValueError(f"unknown futility rule: {futility!r}")
    return design


def look_levels(
    design: LookDesign, significance_level: float, counts: Sequence[int]
) -> tuple[float, ...]:
    """The two-sided level of every planned look (cumulative pair counts)."""
    union = sequential_look_alphas(significance_level, counts)
    if design.design_id == UNION:
        return union
    if design.design_id == EXACT:
        return exact_levels(tuple(sum(union[: i + 1]) for i in range(len(union))), tuple(counts))
    raise ValueError(f"unknown look design: {design.design_id!r}")


def _half_line(bound: float, step: float) -> tuple[list[float], list[float]]:
    """Simpson nodes and weights on [0, bound]; the density is symmetric around 0."""
    n = max(8, 2 * math.ceil(bound / step / 2.0))
    width = bound / n
    nodes = [bound * i / n for i in range(n + 1)]
    weights = [width / 3.0 * (1 if i in (0, n) else 4 if i % 2 else 2) for i in range(n + 1)]
    return nodes, weights


def _density_after(
    nodes: Sequence[float], mass: Sequence[float], gap: float, at: Sequence[float]
) -> list[float]:
    """Density of ``S`` one increment of information ``gap`` later, at the points ``at``.

    A node farther than ``_REACH`` standard deviations of the increment away adds less than
    1e-15 of its mass and is left out; both node lists are evenly spaced and rise from 0.
    """
    norm = 1.0 / math.sqrt(2.0 * math.pi * gap)
    rate = -1.0 / (2.0 * gap)
    reach = _REACH * math.sqrt(gap)
    width = nodes[1]
    exp = math.exp
    density = []
    for y in at:
        first = max(0, math.ceil((y - reach) / width))
        last = math.floor((y + reach) / width) + 1
        total = sum(
            m * exp(rate * (y - x) * (y - x))
            for m, x in zip(mass[first:last], nodes[first:last], strict=True)
        )
        if y < reach:  # the mirrored half of the density
            last = math.floor((reach - y) / width) + 1
            total += sum(
                m * exp(rate * (y + x) * (y + x))
                for m, x in zip(mass[:last], nodes[:last], strict=True)
            )
        density.append(norm * total)
    return density


def _crossing_edge(
    nodes: Sequence[float], mass: Sequence[float], gap: float, target: float, scale: float
) -> float:
    """The edge that ``|S|`` crosses with chance ``target`` after the increment ``gap``.

    Newton steps inside a bracket; the returned edge is never on the unsafe side: its crossing
    chance is at most ``target``.
    """
    root = math.sqrt(2.0 * gap)
    slope = 2.0 / (math.sqrt(math.pi) * root)
    reach = _REACH * math.sqrt(gap)
    low, high = 0.0, 9.0 * scale
    edge = min(high, nodes[-1])
    for _ in range(_SEARCH_STEPS):
        crossing = derivative = 0.0
        first = max(0, math.ceil((edge - reach) / nodes[1]))
        for m, x in zip(mass[first:], nodes[first:], strict=True):
            near, far = (edge - x) / root, (edge + x) / root
            crossing += m * (math.erfc(near) + math.erfc(far))
            derivative += m * (math.exp(-near * near) + math.exp(-far * far))
        if crossing > target:
            low = edge
        else:
            high = edge
            if target - crossing <= _TOLERANCE * target:
                return edge
        # Newton on the logarithm (the tail is close to a parabola there), aimed just inside
        step = (
            math.log(crossing / (target * (1.0 - 0.5 * _TOLERANCE)))
            * crossing
            / (slope * derivative)
            if crossing > 0.0 and derivative > 0.0
            else math.inf
        )
        edge = edge + step
        if not low < edge < high:
            edge = 0.5 * (low + high)
    return high


@lru_cache(maxsize=512)
def exact_levels(spent: tuple[float, ...], counts: tuple[int, ...]) -> tuple[float, ...]:
    """Two-sided nominal level per look so that the chance to have crossed by look ``k`` under no
    difference is exactly ``spent[k]``.

    Works on the scale ``S_k ~ N(0, t_k)`` with independent increments. ``mass`` holds the density
    of "not crossed yet" at the previous look, times the quadrature weights, on the half line.
    """
    if len(spent) != len(counts) or not counts:
        raise ValueError("one spent level per look")
    shares = [count / counts[-1] for count in counts]
    levels: list[float] = []
    nodes: list[float] = []
    mass: list[float] = []
    before = 0.0  # information of the last look that had a boundary
    done = 0.0  # level spent up to it
    for index, (share, total) in enumerate(zip(shares, spent, strict=True)):
        target = total - done
        if target < _NEGLIGIBLE:
            levels.append(_TINY)
            continue
        gap = share - before
        scale = math.sqrt(share)
        if not nodes:
            z = _NORMAL.inv_cdf(1.0 - target / 2.0)
        else:
            z = _crossing_edge(nodes, mass, gap, target, scale) / scale
        levels.append(math.erfc(z / math.sqrt(2.0)))
        done = total
        if index + 1 == len(shares):
            break
        next_gap = shares[index + 1] - share
        new_nodes, weights = _half_line(
            z * scale, min(_GRID_STEP * scale, _GAP_STEP * math.sqrt(next_gap))
        )
        if not nodes:
            norm = 1.0 / math.sqrt(2.0 * math.pi * gap)
            density = [norm * math.exp(-y * y / (2.0 * gap)) for y in new_nodes]
        else:
            density = _density_after(nodes, mass, gap, new_nodes)
        nodes = new_nodes
        mass = [w * d for w, d in zip(weights, density, strict=True)]
        before = share
    return tuple(levels)


def conditional_power(
    *,
    difference: float,
    standard_error: float,
    share: float,
    final_critical: float,
    effect: float,
) -> float:
    """Chance that the last look decides, if the remaining pairs have true difference ``effect``.

    ``difference`` is the mean so far (measured from the threshold), ``share`` the played share of
    the budget. The spread of the pairs is taken as observed.
    """
    final_se = standard_error * math.sqrt(share)
    mean = share * difference + (1.0 - share) * effect
    spread = final_se * math.sqrt(1.0 - share)
    bound = final_critical * final_se
    return 1.0 - _NORMAL.cdf((bound - mean) / spread) + _NORMAL.cdf((-bound - mean) / spread)


def futility_power(
    design: LookDesign,
    *,
    difference: float | None,
    standard_error: float | None,
    threshold: float,
    pairs: int,
    budget: int,
    seeds: int,
    final_level: float,
) -> float | None:
    """The larger of the two conditional powers at ``threshold`` plus and minus the design's
    effect; None when the rule does not apply (no rule, too early, last look, spread unknown).

    A series in which every pair ended equal has no spread, so it always plays its budget."""
    if design.futility_effect_pp is None or difference is None or not standard_error:
        return None
    share = pairs / budget
    if seeds < FUTILITY_MIN_SEEDS or not FUTILITY_MIN_SHARE <= share < 1.0:
        return None
    final_seeds = max(seeds, round(seeds / share))
    critical = student_t_quantile(1.0 - final_level / 2.0, final_seeds - 1)
    effect = design.futility_effect_pp / 100.0
    return max(
        conditional_power(
            difference=difference - threshold,
            standard_error=standard_error,
            share=share,
            final_critical=critical,
            effect=sign * effect,
        )
        for sign in (1.0, -1.0)
    )


@lru_cache(maxsize=512)
def sequential_p_value(p_value: float, look: int, counts: tuple[int, ...]) -> float:
    """The p-value of an ``obf_exact_v1`` series that ended at look ``look`` (1-based) with the
    single-test ``p_value``: the smallest significance level at which that look still decides
    (Jennison and Turnbull's repeated p-value). It is valid under any stop rule, so it can enter
    Holm at the nominal level; the single-test p-value cannot."""
    if not 1 <= look <= len(counts):
        raise ValueError("look must be one of the planned looks")
    if p_value >= 1.0:
        return 1.0

    def level(alpha: float) -> float:
        union = sequential_look_alphas(alpha, counts)[:look]
        spent = tuple(sum(union[: i + 1]) for i in range(look))
        # only ratios of information between looks enter, so the looks after this one do not
        return exact_levels(spent, counts[:look])[-1]

    low, high = 1e-9, 0.999
    at_low, at_high = level(low), level(high)
    if p_value >= at_high:
        return 1.0
    if p_value <= at_low:
        return low
    # Both sides grow smoothly on the log scale; ``high`` always stays on the safe side.
    for _ in range(40):
        share = math.log(p_value / at_low) / math.log(at_high / at_low)
        mid = low * (high / low) ** min(0.98, max(0.02, share + 0.001))
        at_mid = level(mid)
        if at_mid >= p_value:
            high, at_high = mid, at_mid
            if at_mid <= p_value * (1.0 + 1e-3):
                break
        else:
            low, at_low = mid, at_mid
    return high
