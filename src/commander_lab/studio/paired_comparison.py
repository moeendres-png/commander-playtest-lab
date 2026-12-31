"""Paired deck comparison on Studio game logs: base versus variant, same tables.

Two deck lists (a base and a variant with swapped cards) play the same seeds at the
same tables in the same seat; only the deck in the tested seat differs, so the games
form pairs and the difference of the win credits is a paired difference, not the
difference of two independent samples. A comparison carries a question ("is the
difference greater than x percentage points?") and a budget of pairs; after every
planned look it stops by itself once the interval answers the question, and at the
budget it ends ``NOT_DECIDED``. A failed game censors its pair: it is counted and
never scored as a loss.

The statistics are the repository's qualified paired machinery, reused as-is from
``commander_lab.engine.rules.full_game_comparison`` (#731, #832, #870, #1043):
the cluster-robust Student-t interval of the paired differences (one cluster per
seed), the exact sign test on discordant pairs — over the discordant seeds in a
zero-spread look, where the seed is the independent unit — and the O'Brien-Fleming
alpha spending over the planned looks. This module only pairs Studio logs
(``card_outcomes`` exposures), applies the threshold decision the Studio question
asks for, and drives a series of recorded games. It decides no rule; XMage plays
every game. The result is a ``SIMULATED_RESULT``: these pilots, this pod set, this
engine pin.
"""

from __future__ import annotations

import copy
import threading
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, Literal, NotRequired, TypedDict

from commander_lab.bridge_qualification import (
    BRIDGE_AHEAD,
    BRIDGE_ALIGNED,
    QUALIFICATION_REASON_OUTSIDE_SEAT_RANGE,
    outside_qualified_seat_range,
    seat_qualification_fields,
)
from commander_lab.engine.rules.full_game_comparison import (
    cluster_difference_stats,
    cluster_t_statistic,
    effective_p_value,
    pod_decks,
    sequential_look_seed_counts,
    sign_test_p_value,
    student_t_quantile,
)
from commander_lab.models import RulesDeckInput
from commander_lab.qualification.current_boundary.bridge_launcher import (
    canonical_xmage_engine_pin,
)

from .card_outcomes import (
    GameExposure,
    game_exposures,
    pilot_identity,
    table_size_of,
)
from .decision_aid import decision_aid
from .derived_games import (
    SPOT_CHECK_EVERY,
    DerivationRefuted,
    SwapRule,
    derivation_enabled,
    derived_exposure,
    played_transcript,
    swap_rule,
    transcript_if_untouched,
)
from .games import games_folder
from .look_design import (
    EXACT,
    FUTILITY_MIN_SEEDS,
    FUTILITY_MIN_SHARE,
    FUTILITY_POWER,
    FUTILITY_STOP,
    LEGACY_DESIGN,
    LookDesign,
    design_from,
    futility_power,
    look_levels,
)
from .simulations import (
    CONSISTENCY_ORIGIN_ENGINE_PILOT_DEPENDENT,
    CONSISTENCY_ORIGIN_ENGINE_PILOT_INDEPENDENT,
    CONSISTENCY_ORIGIN_EXACT,
    _fmt_win_count,
    build_consistency_table,
    build_validity_block,
    compute_seat_curve,
    wilson_score_interval,
)

if TYPE_CHECKING:
    from .game_pool import GamePool

SCHEMA = "studio-paired-comparison-1"
DATA_CLASS = "SIMULATED_RESULT"
ESTIMAND = (
    "win-credit difference variant minus base over paired games "
    "(same seed, same seat, same other decks); simulated games, these pilots, this pod set"
)
DEFAULT_SIGNIFICANCE_LEVEL = 0.05
DEFAULT_THRESHOLD_PP = 0.0
DEFAULT_MAX_CENSORED_SHARE = 0.05
ASYMMETRIC_CENSORING_P_MAX = 0.25
MIN_BUDGET_PAIRS = 2
MAX_BUDGET_PAIRS = 1000
ARMS = ("base", "variant")

Answer = Literal["ABOVE", "NOT_ABOVE"]
Status = Literal["DECIDED", "NOT_DECIDED", "NO_PAIRS"]
VerdictKey = Literal["BETTER", "WORSE", "NOT_DECIDABLE", "NOT_EVALUABLE"]


class ComparisonVerdict(TypedDict):
    """Symmetric two-sided verdict for a paired deck comparison (SIMULATED_RESULT)."""

    key: VerdictKey
    label_en: str
    label_de: str
    detail_en: str
    detail_de: str
    pairs_completed: int
    budget_pairs: int | None
    difference_pp: float | None
    difference_ci95_pp: list[float] | None
    p_value: float | None
    y_pp: float | None
    detectable_difference_pp: float | None
    alpha: float
    censoring_blocker: str | None


class PairRecord(TypedDict):
    seed: int
    seat: int
    opponents: list[str]
    base_game_id: str
    variant_game_id: str
    base_credit: float
    variant_credit: float
    difference: float
    #: ``"derived"``: the variant game was copied from the base game, not played (#2523).
    variant_source: NotRequired[Literal["derived"]]


class PodPairs(TypedDict):
    opponents: list[str]
    pairs: int


class Question(TypedDict):
    threshold_pp: float
    significance_level: float
    method: str


class SeedSignTest(TypedDict):
    """Discordant / completed seed clusters, not the descriptive pair sign test."""

    discordant: int
    completed: int
    p_value: float


class PairedComparison(TypedDict):
    schema: str
    data_class: str
    estimand: str
    status: Status
    answer: Answer | None
    stop_reason: str
    base_deck_id: str
    variant_deck_id: str
    question: Question
    pairs_completed: int
    pairs_censored: int
    unpaired_base: int
    unpaired_variant: int
    games_failed_base: int
    games_failed_variant: int
    failure_classes: dict[str, dict[str, int]]
    base_rate: float | None
    variant_rate: float | None
    difference_pp: float | None
    difference_ci95_pp: list[float] | None
    decision_alpha: float | None
    decision_level_pct: float | None
    decision_ci_pp: list[float] | None
    detectable_difference_pp: float | None
    variant_only_wins: int
    baseline_only_wins: int
    tied_pairs: int
    #: Share of pairs whose two games ended differently for the tested deck, measured; and
    #: the share two independent games at the observed rates would give,
    #: ``p_base * (1 - p_variant) + p_variant * (1 - p_base)``. Pairing saves games only
    #: when the measured share lies clearly below that reference.
    discordant_share: float | None
    discordant_share_if_independent: float | None
    sign_test_p_value: float | None
    seed_sign_test: NotRequired[SeedSignTest | None]
    seeds: list[int]
    seeds_completed: list[int]
    pods: list[PodPairs]
    tested_seats: list[int]
    engine_commits: list[str]
    bridge_jar_sha256s: list[str]
    bridge_qualification_states: list[str]
    covered_by_sealed_epoch: bool
    qualified_table_size: NotRequired[int]
    seat_range_qualified: NotRequired[bool | None]
    outside_qualified_seat_range: NotRequired[bool]
    qualification_reason: NotRequired[str | None]
    verdict: NotRequired[ComparisonVerdict]
    pilots: list[str]
    decision_policies: list[str]
    engine_pin: str
    looks_planned: int
    #: The stop design of the series (``look_design``): id, futility rule, look counts, levels.
    look_design: NotRequired[dict[str, object]]
    looks_used: int
    pairs_played: int
    execution: dict[str, object]
    validity_block: dict[str, object]
    consistency_table: dict[str, object]
    identity_bindings: NotRequired[dict[str, object]]
    baseline_reuse: NotRequired[dict[str, object] | None]
    #: Variant games copied from the base game instead of played, and their repeats (#2523).
    derived_games: NotRequired[dict[str, object] | None]
    #: The exact budget-bound ordered plan units ``[[seed, seat], ...]`` (#2226);
    #: empty only for the plan-less legacy logs comparison.
    plan_units: NotRequired[list[list[int]]]
    #: Qualified identity acceptance (#2226 S3): VERIFIED only when every
    #: required expected identity was bound and matched; absent evidence is
    #: UNKNOWN and never eligible, legacy results stay legacy.
    identity_acceptance: NotRequired[dict[str, object]]
    #: Where ``engine_pin`` came from: recorded, or the current canonical pin
    #: shown while no engine commit was recorded (never masked as recorded).
    engine_pin_source: NotRequired[str]
    warnings: list[str]
    pairs: list[PairRecord]


class LookSnapshot(PairedComparison):
    """The state of a series at one planned look, handed to the ``on_look`` observer (#1828).

    It is the look's own ``_summarize`` result (the interval at this look's spent level, the sign
    test, the counts over the pairs completed so far) plus where in the series the look sits. It
    is a descriptive interim, never a decision: only the series result decides. ``look_decides``
    says whether this look would end the series (an answer and no censoring blocker).
    """

    look_index: int
    look_alpha: float
    pairs_attempted: int
    censoring_blocker: str | None
    look_decides: bool


#: Observer of the planned looks of a series; read-only, a failure in it never reaches the series.
LookObserver = Callable[[LookSnapshot], None]


class PlayedGame(TypedDict):
    """One played game of a comparison series: its exposure, or why there is none."""

    exposure: GameExposure | None
    failure_class: str | None
    source: NotRequired[Literal["played", "reused", "derived"]]
    reused_from_series_id: NotRequired[str]
    reused_from_game_id: NotRequired[str]
    game_key: NotRequired[str]
    semantic_transcript_sha256: NotRequired[str]
    spot_check_verified: NotRequired[bool]


#: Plays one game of one arm ("base" or "variant") at (seed, seat) and reports it.
PairPlayer = Callable[[str, int, int], PlayedGame]

_METHOD_LOGS = (
    "One look at the full significance level over the pairs found in the logs. "
    "Cluster-robust Student-t interval of the paired win-credit differences (one "
    "cluster per seed, commander_lab.engine.rules.full_game_comparison."
    "cluster_difference_stats); the look decides when that interval at the look's "
    "level lies entirely above the threshold (difference greater) or entirely at or "
    "below it (not greater). A zero-spread look (no variation between the seed "
    "clusters) decides only through the exact sign test on the discordant seeds "
    "at the look's level: the seat rotations of one seed share one library "
    "shuffle, so the seed, not the pair, is the independent unit. Failed games "
    "censor their pair and never count as a loss."
)
_METHOD_SERIES = (
    "Looks at fixed cumulative pair counts; the level of each look is spent along an "
    "O'Brien-Fleming-type Lan-DeMets function over the planned looks "
    "(commander_lab.engine.rules.full_game_comparison.sequential_look_alphas), so "
    "repeated looking keeps the overall level. Cluster-robust Student-t interval of "
    "the paired win-credit differences (one cluster per seed, cluster_difference_stats); "
    "a look decides when that interval at the look's level lies entirely above the "
    "threshold (difference greater) or entirely at or below it (not greater). A "
    "zero-spread look (no variation between the seed clusters) decides only "
    "through the exact sign test on the discordant seeds at the look's level: "
    "the seat rotations of one seed share one library shuffle, so the seed, not "
    "the pair, is the independent unit. Failed games censor their pair and never "
    "count as a loss."
)
_METHOD_SERIES_EXACT = _METHOD_SERIES.replace(
    "(commander_lab.engine.rules.full_game_comparison.sequential_look_alphas), so "
    "repeated looking keeps the overall level.",
    "with exact boundaries from the joint distribution of the looks "
    "(commander_lab.studio.look_design), so repeated looking keeps the overall level. A look may "
    "end the series undecided when a decision within the budget has become unlikely "
    "(non-binding futility rule).",
)


def _pp(value: float) -> float:
    return round(value * 100.0, 3)


def ordered_plan_units(
    seeds: Sequence[int], tested_seats: Sequence[int], budget_pairs: int
) -> list[tuple[int, int]]:
    """The one budget-bound ordered plan of a paired series (#2226 S1).

    Units run seed by seed, seat by seat, cut exactly at ``budget_pairs``:
    eight seats, nine seeds and a budget of 65 plan 65 units, never the full
    72 seed/seat combinations. Progress, append, preload, live, final,
    export and resume all derive their unit set from this builder, so an
    extra progress key outside the budget is rejected everywhere instead of
    being silently relabelled or truncated. A budget above the planned
    combinations, duplicate seeds/seats or non-integer values fail closed.
    """
    if type(budget_pairs) is not int or budget_pairs < 1:
        raise ValueError("budget_pairs muss mindestens 1 sein")
    seed_list = list(seeds)
    seat_list = list(tested_seats)
    if not seed_list or not seat_list:
        raise ValueError("seeds and tested_seats must not be empty")
    if any(type(seed) is not int for seed in seed_list) or len(set(seed_list)) != len(seed_list):
        raise ValueError("seeds must be unique integers (a repeated seed would double-count)")
    if any(type(seat) is not int or seat < 0 for seat in seat_list) or len(set(seat_list)) != len(
        seat_list
    ):
        raise ValueError(f"tested_seats must be unique seats of the table (got {seat_list})")
    units = [(seed, seat) for seed in seed_list for seat in seat_list]
    if budget_pairs > len(units):
        raise ValueError(
            f"budget of {budget_pairs} pairs exceeds the {len(units)} planned units "
            "(seeds x tested seats); plan more seeds"
        )
    return units[:budget_pairs]


def _identity_field(
    missing: list[str],
    mismatched: list[str],
    field: str,
    expected: str | None,
    recorded: object,
) -> None:
    if not expected or expected == "UNKNOWN":
        missing.append(f"expected_{field}")
    elif not isinstance(recorded, str) or not recorded or recorded == "UNKNOWN":
        missing.append(field)
    elif recorded != expected:
        mismatched.append(field)


def identity_evidence(
    played: Mapping[str, object],
    *,
    seat: int,
    expected_deck_id: str | None = None,
    expected_seed: int | None = None,
    expected_revision_id: str | None = None,
    expected_deck_hash: str | None = None,
    expected_opponent_ids: Sequence[str] | None = None,
    expected_opponent_revision_ids: Mapping[str, str | None] | None = None,
    expected_opponent_deck_hashes: Mapping[str, str | None] | None = None,
    expected_engine_commit: str | None = None,
    expected_bridge_jar_sha256: str | None = None,
    expected_bridge_qualification_state: str | None = None,
    expected_pilot: str | None = None,
    expected_decision_policy: str | None = None,
    expected_game_id: str | None = None,
    expected_game_key: str | None = None,
) -> dict[str, object]:
    """Qualified identity evidence of one played game (#2226 S3).

    Credit validation (``validate_played_game``) stays the exploratory
    ``SIMULATED_RESULT`` gate: a recorded identity that disagrees censors,
    a field a legacy path never recorded does not invent one. This is the
    stricter acceptance view on top: every required identity (tested and
    opponent revision/hash, engine, bridge, pilot, policy, game id) must
    be bound in the plan *and* recorded *and* equal, otherwise the game is
    ``UNKNOWN`` (absent evidence) or ``MISMATCH`` and never eligible for
    exact-revision acceptance. A failure-only game has no identity
    evidence at all. A reused baseline game is identified by its game key
    and source game id instead of the planned game id; the key must be the
    plan-bound ``expected_game_key`` -- a self-consistent reuse record
    without that binding is ``UNKNOWN``, never ``VERIFIED``. The recorded
    table must be exactly the planned one: ``expected_opponent_ids`` is
    required, the seat rows must be seats ``0..n-1`` exactly once each
    (a duplicate seat row never verifies), and the opponents in seat
    order must be the planned rotation. A matching game is still diagnostic
    on its own: only the pair-level summary can grant acceptance.
    """
    missing: list[str] = []
    mismatched: list[str] = []
    if played.get("source") == "derived":
        missing.append("played_game")  # a copied result is a model: nothing verifies it as played
    exposure = played.get("exposure")
    if not isinstance(exposure, Mapping):
        missing.append("exposure")
        return {
            "status": "UNKNOWN",
            "eligible_for_qualified_acceptance": False,
            "missing": missing,
            "mismatched": [],
        }
    rows = exposure.get("seats")
    by_seat: dict[int, Mapping[str, object]] = {}
    if not isinstance(rows, list) or not rows:
        mismatched.append("seat_rows")
    else:
        for row in rows:
            if (
                not isinstance(row, Mapping)
                or type(row.get("seat")) is not int
                or not isinstance(row.get("deck_id"), str)
                or int(row["seat"]) in by_seat
            ):
                mismatched.append("seat_rows")
                continue
            by_seat[int(row["seat"])] = row
    if expected_opponent_ids is None:
        missing.append("expected_opponent_ids")
    else:
        planned_opponents = expected_opponents(expected_opponent_ids, seat)
        recorded_opponents = [str(by_seat[s]["deck_id"]) for s in sorted(by_seat) if s != seat]
        if sorted(by_seat) != list(range(len(planned_opponents) + 1)):
            mismatched.append("seat_rows")
        elif recorded_opponents != planned_opponents:
            mismatched.append("opponent_ids")
        for field, expected_map in (
            ("opponent_revision_ids", expected_opponent_revision_ids),
            ("opponent_deck_hashes", expected_opponent_deck_hashes),
        ):
            if expected_map is not None and set(expected_map) - set(expected_opponent_ids):
                mismatched.append(field)
    tested = by_seat.get(seat, {})
    _identity_field(missing, mismatched, "deck_id", expected_deck_id, tested.get("deck_id"))
    if type(expected_seed) is not int:
        missing.append("expected_seed")
    elif type(exposure.get("seed")) is not int:
        missing.append("seed")
    elif exposure.get("seed") != expected_seed:
        mismatched.append("seed")
    _identity_field(
        missing, mismatched, "revision_id", expected_revision_id, tested.get("revision_id")
    )
    _identity_field(missing, mismatched, "deck_hash", expected_deck_hash, tested.get("deck_hash"))
    opponents = [row for s, row in sorted(by_seat.items()) if s != seat]
    for field, expected_map, row_field in (
        ("opponent_revision_id", expected_opponent_revision_ids, "revision_id"),
        ("opponent_deck_hash", expected_opponent_deck_hashes, "deck_hash"),
    ):
        if expected_map is None:
            missing.append(f"expected_{field}s")
            continue
        for row in opponents:
            deck_id = row.get("deck_id")
            expected = expected_map.get(deck_id) if isinstance(deck_id, str) else None
            _identity_field(missing, mismatched, field, expected, row.get(row_field))
    _identity_field(
        missing, mismatched, "engine_commit", expected_engine_commit, exposure.get("engine_commit")
    )
    _identity_field(
        missing,
        mismatched,
        "bridge_jar_sha256",
        expected_bridge_jar_sha256,
        exposure.get("bridge_jar_sha256"),
    )
    _identity_field(
        missing,
        mismatched,
        "bridge_qualification_state",
        expected_bridge_qualification_state,
        exposure.get("bridge_qualification_state"),
    )
    pilot = pilot_identity(exposure)  # type: ignore[arg-type]
    _identity_field(missing, mismatched, "pilot", expected_pilot, pilot)
    _identity_field(
        missing,
        mismatched,
        "decision_policy",
        expected_decision_policy,
        exposure.get("decision_policy"),
    )
    if played.get("source") == "reused":
        _identity_field(missing, mismatched, "game_key", expected_game_key, played.get("game_key"))
        # Both game ids must be recorded: a bound game key does not replace
        # them, and absent ids never agree by both being None.
        reused_from = played.get("reused_from_game_id")
        recorded_game_id = exposure.get("game_id")
        for field, value in (
            ("reused_from_game_id", reused_from),
            ("game_id", recorded_game_id),
        ):
            if not isinstance(value, str) or not value or value == "UNKNOWN":
                missing.append(field)
        if (
            isinstance(reused_from, str)
            and reused_from
            and isinstance(recorded_game_id, str)
            and recorded_game_id
            and reused_from != recorded_game_id
        ):
            mismatched.append("game_id")
    else:
        _identity_field(missing, mismatched, "game_id", expected_game_id, exposure.get("game_id"))
    missing = sorted(set(missing))
    mismatched = sorted(set(mismatched))
    status = "MISMATCH" if mismatched else ("UNKNOWN" if missing else "VERIFIED")
    return {
        "status": status,
        "eligible_for_qualified_acceptance": False,
        "missing": missing,
        "mismatched": mismatched,
    }


def summarize_identity_evidence(
    evidences: Sequence[Mapping[str, object]],
    *,
    legacy: bool = False,
    legacy_reason: str | None = None,
    pairs_accepted: int | None = None,
    result_blockers: Iterable[str] = (),
) -> dict[str, object]:
    """Accept only a complete set of credited pairs with verified identities.

    Keep per-game evidence, even for attempts rejected by the result validator,
    without treating that identity evidence as qualified acceptance.
    """

    def _names(key: str) -> list[str]:
        names: set[str] = set()
        for evidence in evidences:
            value = evidence.get(key)
            if isinstance(value, (list, tuple)):
                names.update(str(item) for item in value)
        return sorted(names)

    missing = _names("missing")
    mismatched = _names("mismatched")
    blockers = sorted(set(result_blockers))
    if pairs_accepted is None or pairs_accepted < 1 or len(evidences) != 2 * pairs_accepted:
        missing = sorted({*missing, "accepted_pairs"})
    if legacy:
        status = "UNKNOWN"
        if "legacy_identity" not in missing:
            missing = sorted([*missing, "legacy_identity"])
    elif mismatched:
        status = "MISMATCH"
    elif missing or blockers:
        status = "UNKNOWN"
        if not evidences and "completed_games" not in missing:
            missing = sorted([*missing, "completed_games"])
    else:
        status = "VERIFIED"
    return {
        "status": status,
        "eligible_for_qualified_acceptance": status == "VERIFIED" and not legacy,
        "legacy": legacy,
        "legacy_reason": legacy_reason,
        "games_checked": len(evidences),
        "pairs_accepted": pairs_accepted,
        "result_blockers": blockers,
        "missing": missing,
        "mismatched": mismatched,
    }


def read_result_identity_acceptance(
    result: Mapping[str, object] | None, *, counts_as_result: bool = True
) -> dict[str, object]:
    """Project stored evidence without treating an old identity-only flag as a receipt."""
    record = result or {}
    stored = record.get("identity_acceptance")
    if not isinstance(stored, Mapping):
        return summarize_identity_evidence(
            [], legacy=True, legacy_reason="stored series without identity acceptance"
        )

    display = dict(stored)
    status = stored.get("status")
    if status != "VERIFIED":
        display["status"] = "MISMATCH" if status == "MISMATCH" else "UNKNOWN"
        display["eligible_for_qualified_acceptance"] = False
        return display

    accepted = stored.get("pairs_accepted")
    completed = record.get("pairs_completed")
    censored = record.get("pairs_censored")
    checked = stored.get("games_checked")
    if (
        counts_as_result
        and stored.get("legacy") is False
        and stored.get("eligible_for_qualified_acceptance") is True
        and type(accepted) is int
        and accepted > 0
        and type(completed) is int
        and completed == accepted
        and type(censored) is int
        and censored == 0
        and type(checked) is int
        and checked == 2 * accepted
        and stored.get("result_blockers") == []
        and stored.get("missing") == []
        and stored.get("mismatched") == []
    ):
        return display

    display = _downgrade_result_identity(display, "result_acceptance")
    if "pairs_accepted" not in stored or "result_blockers" not in stored:
        display.update(legacy=True, legacy_reason="stored identity without accepted-pair receipt")
    return display


def _downgrade_result_identity(evidence: Mapping[str, object], *reasons: str) -> dict[str, object]:
    missing = evidence.get("missing")
    fields = (
        {item for item in missing if isinstance(item, str)} if isinstance(missing, list) else set()
    )
    return {
        **evidence,
        "status": "MISMATCH" if evidence.get("status") == "MISMATCH" else "UNKNOWN",
        "eligible_for_qualified_acceptance": False,
        "missing": sorted({*fields, *reasons}),
    }


def stored_series_plan_units(raw: Mapping[str, object]) -> list[list[int]]:
    """Rebuild the plan from its source fields, without coercing types."""
    plan = raw.get("seed_plan")
    if not isinstance(plan, Mapping):
        return []
    first = plan.get("first_seed")
    count = plan.get("seeds_planned")
    budget = raw.get("budget_pairs")
    seats = raw.get("tested_seats")
    if (
        type(first) is not int
        or type(count) is not int
        or count < 1
        or type(budget) is not int
        or not 1 <= budget <= MAX_BUDGET_PAIRS
        or not isinstance(seats, list)
        or not 1 <= len(seats) <= 8
        or any(type(seat) is not int or not 0 <= seat < 8 for seat in seats)
    ):
        return []
    if "last_seed" in plan and (
        type(plan["last_seed"]) is not int or plan["last_seed"] != first + count - 1
    ):
        return []
    # The canonical builder only consumes the first budget units. Limit
    # expansion even for a malformed stored seed count.
    try:
        return [
            [seed, seat]
            for seed, seat in ordered_plan_units(
                range(first, first + min(count, budget)), seats, budget
            )
        ]
    except ValueError:
        return []


def _same_ordered_units(value: object, expected: list[list[int]]) -> bool:
    return (
        isinstance(value, list)
        and all(
            isinstance(unit, list) and len(unit) == 2 and all(type(part) is int for part in unit)
            for unit in value
        )
        and value == expected
    )


def _receipt_pairs_match(pairs: object, expected: list[list[int]], opponent_ids: list[str]) -> bool:
    if not isinstance(pairs, list) or len(pairs) != len(expected):
        return False
    game_ids: set[str] = set()
    for pair, (seed, seat) in zip(pairs, expected, strict=True):
        if not isinstance(pair, Mapping):
            return False
        if (
            type(pair.get("seed")) is not int
            or pair["seed"] != seed
            or type(pair.get("seat")) is not int
            or pair["seat"] != seat
            or seat >= len(opponent_ids) + 1
            or pair.get("opponents") != expected_opponents(opponent_ids, seat)
        ):
            return False
        for key in ("base_game_id", "variant_game_id"):
            game_id = pair.get(key)
            if (
                not isinstance(game_id, str)
                or not game_id.strip()
                or game_id == "UNKNOWN"
                or game_id in game_ids
            ):
                return False
            game_ids.add(game_id)
        base = pair.get("base_credit")
        variant = pair.get("variant_credit")
        delta = pair.get("difference")
        if (
            not isinstance(base, (int, float))
            or isinstance(base, bool)
            or not 0.0 <= base <= 1.0
            or not isinstance(variant, (int, float))
            or isinstance(variant, bool)
            or not 0.0 <= variant <= 1.0
            or not isinstance(delta, (int, float))
            or isinstance(delta, bool)
            or not -1.0 <= delta <= 1.0
            or abs(delta - (variant - base)) > 1e-9
        ):
            return False
    return True


def _receipt_bindings_match(
    raw: Mapping[str, object], plan: Mapping[str, object], result: Mapping[str, object]
) -> bool:
    """Compare persisted inputs with the independently captured run inputs.

    This detects inconsistent records, not coordinated forgery of the store.
    """
    snapshot = result.get("identity_bindings")
    opponents = raw.get("opponent_deck_ids")
    series = raw.get("series_id")
    if (
        not isinstance(snapshot, Mapping)
        or snapshot.get("schema") != "paired-bindings-v1"
        or not isinstance(series, str)
        or not series.strip()
        or series == "UNKNOWN"
        or snapshot.get("series_id") != series
        or not isinstance(opponents, list)
        or not all(isinstance(item, str) for item in opponents)
        or snapshot.get("opponent_deck_ids") != opponents
    ):
        return False
    for arm in ARMS:
        key = f"{arm}_deck_id"
        deck = result.get(key)
        if (
            not isinstance(deck, str)
            or not deck.strip()
            or deck == "UNKNOWN"
            or snapshot.get(key) != deck
            or raw.get(key) != deck
        ):
            return False
    for key, keys in (
        ("expected_revision_ids", set(ARMS)),
        ("expected_deck_hashes", set(ARMS)),
        ("expected_opponent_revision_ids", set(opponents)),
        ("expected_opponent_deck_hashes", set(opponents)),
    ):
        values = plan.get(key)
        if (
            not isinstance(values, Mapping)
            or set(values) != keys
            or any(
                not isinstance(v, str) or not v.strip() or v == "UNKNOWN" for v in values.values()
            )
            or snapshot.get(key) != values
        ):
            return False

    revisions = plan["expected_revision_ids"]
    opponent_revisions = plan["expected_opponent_revision_ids"]
    if not isinstance(revisions, Mapping) or not isinstance(opponent_revisions, Mapping):
        return False
    if any(raw.get(f"{arm}_ref") != revisions[arm] for arm in ARMS):
        return False
    if raw.get("opponent_ids") != [opponent_revisions[deck_id] for deck_id in opponents]:
        return False

    pairs = result.get("pairs")
    if not isinstance(pairs, list) or snapshot.get("pairs") != pairs:
        return False
    summary = result.get("baseline_reuse")
    if summary is not None and not isinstance(summary, Mapping):
        return False
    rows = summary.get("reused_games") if isinstance(summary, Mapping) else []
    if not isinstance(rows, list) or (
        summary is not None
        and (
            summary.get("enabled") is not True
            or type(summary.get("reused_count")) is not int
            or summary.get("reused_count") != len(rows)
        )
    ):
        return False
    sources: dict[tuple[int, int], dict[str, object]] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            return False
        seed, seat = row.get("seed"), row.get("seat")
        if type(seed) is not int or type(seat) is not int or (seed, seat) in sources:
            return False
        origin = {k: row.get(k) for k in ("source_game_id", "source_series_id", "game_key")}
        if any(not isinstance(v, str) or not v.strip() or v == "UNKNOWN" for v in origin.values()):
            return False
        sources[seed, seat] = origin
    used = []
    for pair in pairs:
        if not isinstance(pair, Mapping):
            return False
        seed, seat = pair.get("seed"), pair.get("seat")
        if type(seed) is not int or type(seat) is not int:
            return False
        reused_origin = sources.get((seed, seat))
        if reused_origin:
            used.append({"seed": seed, "seat": seat, **reused_origin})
        for arm in ARMS:
            expected = (
                reused_origin["source_game_id"]
                if arm == "base" and reused_origin
                else f"{series}-{arm}-s{seed}-t{seat}"
            )
            if pair.get(f"{arm}_game_id") != expected:
                return False
    if len(used) != len(sources) or snapshot.get("reused") != used:
        return False
    # A verified result has no censored pairs. Early stops and rotations
    # describe only the accepted prefix, not every planned seed and seat.
    for field, column in (("seeds", "seed"), ("seeds_completed", "seed"), ("tested_seats", "seat")):
        recorded = result.get(field)
        if (
            not isinstance(recorded, list)
            or any(type(value) is not int for value in recorded)
            or recorded != sorted({pair[column] for pair in pairs})
        ):
            return False
    return True


def _futility_end_matches_plan(
    raw: Mapping[str, object], result: Mapping[str, object], accepted: int, budget: int
) -> bool:
    """A futility stop is a planned end only if the plan names the rule and the series stopped at
    one of its look counts before the last, with a recorded chance below the rule's bound."""
    plan = raw.get("seed_plan")
    recorded = result.get("look_design")
    every = raw.get("look_every_pairs")
    if not isinstance(plan, Mapping) or not isinstance(recorded, Mapping):
        return False
    try:
        design = design_from(plan.get("look_design"))
        if design.futility_effect_pp is None or design_from(recorded) != design:
            return False
    except ValueError:
        return False
    pairs = result.get("pairs")
    seeds = (
        {p["seed"] for p in pairs if isinstance(p, Mapping) and type(p.get("seed")) is int}
        if isinstance(pairs, list)
        else set()
    )
    power = recorded.get("futility_power")
    return (
        type(every) is int
        and every >= 1
        and accepted < budget
        and accepted % every == 0
        and accepted >= FUTILITY_MIN_SHARE * budget
        and len(seeds) >= FUTILITY_MIN_SEEDS
        and isinstance(power, float)
        and 0.0 <= power <= FUTILITY_POWER
    )


def read_stored_series_identity_acceptance(
    raw: Mapping[str, object], *, counts_as_result: bool
) -> dict[str, object]:
    """Fail closed on inconsistent stored pair, count, plan or terminal evidence."""
    stored_result = raw.get("result")
    result = stored_result if isinstance(stored_result, Mapping) else {}
    receipt = read_result_identity_acceptance(
        result, counts_as_result=counts_as_result and raw.get("status") == "completed"
    )
    plan = raw.get("identity_plan")
    if not isinstance(plan, Mapping) or plan.get("legacy") is not False:
        return {
            **_downgrade_result_identity(receipt, "legacy_identity"),
            "legacy": True,
            "legacy_reason": "stored series without a nonlegacy identity plan",
        }
    if receipt.get("eligible_for_qualified_acceptance") is not True:
        return receipt
    units = stored_series_plan_units(raw)
    accepted = result.get("pairs_completed")
    if type(accepted) is not int or accepted < 1:
        return _downgrade_result_identity(receipt, "result_acceptance")
    problems: list[str] = []
    if (
        not units
        or not _same_ordered_units(plan.get("plan_units"), units)
        or not _same_ordered_units(result.get("plan_units"), units)
        or ("plan_units" in raw and not _same_ordered_units(raw["plan_units"], units))
    ):
        problems.append("plan_units")
    if not _receipt_bindings_match(raw, plan, result):
        problems.append("receipt_bindings")
    opponents = raw.get("opponent_deck_ids")
    if (
        accepted > len(units)
        or not isinstance(opponents, list)
        or not opponents
        or any(not isinstance(opp, str) or not opp.strip() or opp == "UNKNOWN" for opp in opponents)
        or not _receipt_pairs_match(result.get("pairs"), units[:accepted], opponents)
    ):
        problems.append("accepted_pair_rows")
    for binding, recorded in (
        ("expected_engine_commit", "engine_commits"),
        ("expected_bridge_jar_sha256", "bridge_jar_sha256s"),
        ("expected_bridge_qualification_state", "bridge_qualification_states"),
        ("expected_pilot", "pilots"),
        ("expected_decision_policy", "decision_policies"),
    ):
        value = plan.get(binding)
        if (
            not isinstance(value, str)
            or not value.strip()
            or value == "UNKNOWN"
            or result.get(recorded) != [value]
        ):
            problems.append(recorded)
    if any(
        type(result.get(key)) is not int or result[key] != expected
        for key, expected in (
            ("pairs_played", accepted),
            ("games_failed_base", 0),
            ("games_failed_variant", 0),
            ("unpaired_base", 0),
            ("unpaired_variant", 0),
        )
    ) or (
        "pairs_attempted" in raw
        and (type(raw["pairs_attempted"]) is not int or raw["pairs_attempted"] != accepted)
    ):
        problems.append("attempt_counts")
    if result.get("failure_classes") != {"base": {}, "variant": {}}:
        problems.append("failure_classes")
    answer = result.get("answer")
    stop_reason = result.get("stop_reason")
    status = result.get("status")
    decided = (
        status == "DECIDED"
        and answer in ("ABOVE", "NOT_ABOVE")
        and stop_reason == f"DECIDED_{answer}"
    )
    exhausted = (
        status == "NOT_DECIDED"
        and answer is None
        and stop_reason == "BUDGET_EXHAUSTED"
        and accepted == len(units)
    )
    futile = (
        status == "NOT_DECIDED"
        and answer is None
        and stop_reason == FUTILITY_STOP
        and _futility_end_matches_plan(raw, result, accepted, len(units))
    )
    partial = result.get("partial")
    if not (decided or exhausted or futile) or (partial is not None and partial is not False):
        problems.append("terminal_result")
    return _downgrade_result_identity(receipt, *problems) if problems else receipt


def _credit_at(game: GameExposure, seat: int, deck_id: str) -> float | None:
    """The win credit of ``deck_id`` seated at ``seat`` in this game, or None."""
    for row in game["seats"]:
        if row["seat"] == seat and row["deck_id"] == deck_id:
            return row["win_credit"]
    return None


def expected_opponents(opponent_ids: Sequence[str], seat: int) -> list[str]:
    """The other seats' deck ids, in seat order, for a tested seat (``pod_decks`` rotation)."""
    count = len(opponent_ids) + 1
    order: list[str | None] = [None, *opponent_ids]
    return [str(order[(index - seat) % count]) for index in range(count) if index != seat]


def validate_played_game(
    played: Mapping[str, object],
    *,
    seed: int,
    seat: int,
    deck_id: str,
    opponent_ids: Sequence[str] | None = None,
    expected_revision_id: str | None = None,
    expected_deck_hash: str | None = None,
    expected_opponent_revision_ids: Mapping[str, str | None] | None = None,
    expected_opponent_deck_hashes: Mapping[str, str | None] | None = None,
    expected_engine_commit: str | None = None,
    expected_bridge_jar_sha256: str | None = None,
    expected_bridge_qualification_state: str | None = None,
    expected_pilot: str | None = None,
    expected_decision_policy: str | None = None,
    expected_game_id: str | None = None,
    expected_game_key: str | None = None,
) -> tuple[float | None, str | None]:
    """Plan-bound identity check of one played game before any credit (#2226).

    Returns ``(credit, None)`` for a game that is exactly the planned unit, or
    ``(None, failure_class)`` when it is not: exposure and failure together, an
    exposure seed other than the planned seed, the arm's deck not seated at the
    tested seat (``Misseated``), opponents other than the planned ``pod_decks``
    rotation, a win credit that disagrees with ``winner_seats``, or a recorded
    revision/deck hash that disagrees with the planned one. A plain failure (no
    exposure) returns its failure class unchanged.

    When ``opponent_ids`` is known (every production path: the series job, the
    CLI, progress/resume), the seat rows must be exactly the planned table:
    seats ``0..n-1`` with the opponents in the planned rotation order. A
    foreign, missing or extra opponent seat censors (``OpponentMismatch``).
    Only when ``opponent_ids`` is unknown (legacy callers that never recorded
    the pod) is there a narrow legacy path: the tested seat/deck and the
    credit are checked here and the opponents are bound solely by the pair's
    cross-arm opponent equality (``_pair_identity_problem``).

    A draw is a terminal result: ``winner_seats=[]`` with credit ``0.0`` on
    every seat is valid. A winner seat outside the recorded seats censors, as
    does a missing ``winner_seats`` whose seat credits are not a terminal
    pattern (all zero, or ``k`` seats at ``1/k`` and the rest zero). A
    recorded revision/deck hash that disagrees with the expected one censors;
    a field a path genuinely does not record is not invented (missing
    revision/hash is not checked for credit; ``identity_evidence`` reports
    it UNKNOWN for qualified acceptance). The same expected-vs-recorded
    rule covers opponent revision/hash, engine commit, bridge jar and
    qualification state, pilot, decision policy and the planned game id
    when the caller binds them (#2226 S3).
    """
    exposure = played.get("exposure")
    failure = played.get("failure_class")
    if exposure is None:
        return None, failure if isinstance(failure, str) and failure else "Unfinished"
    if failure is not None:
        return None, "ExposureAndFailure"
    if not isinstance(exposure, Mapping):
        return None, "InvalidExposure"
    if type(exposure.get("seed")) is not int or exposure.get("seed") != seed:
        return None, "SeedMismatch"
    game_id = exposure.get("game_id")
    if not isinstance(game_id, str) or not game_id:
        return None, "InvalidExposure"
    rows = exposure.get("seats")
    if not isinstance(rows, list) or not rows:
        return None, "InvalidExposure"
    by_seat: dict[int, Mapping[str, object]] = {}
    for row in rows:
        if not isinstance(row, Mapping) or type(row.get("seat")) is not int:
            return None, "InvalidExposure"
        row_seat = int(row["seat"])
        if row_seat in by_seat or not isinstance(row.get("deck_id"), str):
            return None, "InvalidExposure"
        by_seat[row_seat] = row
    tested = by_seat.get(seat)
    if tested is None or tested.get("deck_id") != deck_id:
        return None, "Misseated"
    if any(row.get("deck_id") == deck_id for s, row in by_seat.items() if s != seat):
        return None, "Misseated"
    opponents = [str(by_seat[s]["deck_id"]) for s in sorted(by_seat) if s != seat]
    if opponent_ids is not None:
        # Known pod: exactly the planned table, no foreign/missing/extra seat.
        expected = expected_opponents(opponent_ids, seat)
        if sorted(by_seat) != list(range(len(expected) + 1)) or opponents != expected:
            return None, "OpponentMismatch"
    revision = tested.get("revision_id")
    if expected_revision_id and revision is not None and revision != expected_revision_id:
        return None, "RevisionMismatch"
    deck_hash = tested.get("deck_hash")
    if expected_deck_hash and deck_hash is not None and deck_hash != expected_deck_hash:
        return None, "DeckHashMismatch"
    # Opponent deck states (#2226 S3 G1): the seat rows record revision/hash
    # for every seat, so a same-deck_id opponent at another state censors
    # exactly like a wrong tested deck. Missing recorded values stay the
    # legacy exploratory path; identity_evidence marks them UNKNOWN.
    for row_seat, row in by_seat.items():
        if row_seat == seat:
            continue
        opp_id = str(row["deck_id"])
        opp_revision = row.get("revision_id")
        expected_opp_revision = (expected_opponent_revision_ids or {}).get(opp_id)
        if (
            expected_opp_revision
            and opp_revision is not None
            and opp_revision != expected_opp_revision
        ):
            return None, "OpponentRevisionMismatch"
        opp_hash = row.get("deck_hash")
        expected_opp_hash = (expected_opponent_deck_hashes or {}).get(opp_id)
        if expected_opp_hash and opp_hash is not None and opp_hash != expected_opp_hash:
            return None, "OpponentDeckHashMismatch"
    # Provenance expected-vs-recorded (#2226 S3 G2): a uniformly wrong
    # engine/bridge/pilot/policy is a mismatch, not invisible variety.
    provenance_checks: tuple[tuple[str | None, object, str], ...] = (
        (expected_engine_commit, exposure.get("engine_commit"), "EngineCommitMismatch"),
        (expected_bridge_jar_sha256, exposure.get("bridge_jar_sha256"), "BridgeJarMismatch"),
        (
            expected_bridge_qualification_state,
            exposure.get("bridge_qualification_state"),
            "BridgeQualificationMismatch",
        ),
        (expected_pilot, pilot_identity(exposure), "PilotMismatch"),  # type: ignore[arg-type]
        (expected_decision_policy, exposure.get("decision_policy"), "DecisionPolicyMismatch"),
    )
    for expected_value, recorded, problem in provenance_checks:
        if (
            expected_value
            and expected_value != "UNKNOWN"
            and recorded is not None
            and recorded != expected_value
        ):
            return None, problem
    if (
        expected_game_key
        and played.get("source") == "reused"
        and played.get("game_key") != expected_game_key
    ):
        return None, "GameKeyMismatch"
    if expected_game_id and game_id != expected_game_id:
        # A reused baseline game keeps its source id, bound by game key.
        reused_ok = (
            played.get("source") == "reused"
            and bool(played.get("game_key"))
            and (not expected_game_key or played.get("game_key") == expected_game_key)
            and played.get("reused_from_game_id") == game_id
        )
        if not reused_ok:
            return None, "GameIdMismatch"
    credits: dict[int, float] = {}
    for row_seat, row in by_seat.items():
        row_credit = row.get("win_credit")
        if not isinstance(row_credit, (int, float)) or isinstance(row_credit, bool):
            return None, "CreditMismatch"
        if not 0.0 <= row_credit <= 1.0:
            return None, "CreditMismatch"
        credits[row_seat] = float(row_credit)
    winners = exposure.get("winner_seats")
    if winners is not None:
        if (
            not isinstance(winners, list)
            or any(type(w) is not int or w not in by_seat for w in winners)
            or len(set(winners)) != len(winners)
        ):
            return None, "CreditMismatch"
        # Empty winners is a draw: every seat's credit is 0.0 (card_outcomes._credit).
        for row_seat, row_credit in credits.items():
            expected_credit = 1.0 / len(winners) if row_seat in winners else 0.0
            if abs(row_credit - expected_credit) > 1e-9:
                return None, "CreditMismatch"
    else:
        # No winner list recorded: the credits themselves must be a terminal
        # pattern, never an arbitrary tested-seat credit.
        nonzero = [c for c in credits.values() if c > 0.0]
        if nonzero and (
            any(abs(c - nonzero[0]) > 1e-9 for c in nonzero)
            or abs(len(nonzero) * nonzero[0] - 1.0) > 1e-9
        ):
            return None, "CreditMismatch"
    return credits[seat], None


def _pair_identity_problem(
    base: Mapping[str, object], variant: Mapping[str, object], seat: int
) -> str | None:
    """Cross-arm identity of a pair: same opponents in order, two different games."""
    exposures = []
    for played in (base, variant):
        exposure = played.get("exposure")
        if not isinstance(exposure, Mapping):
            return None
        exposures.append(exposure)
    if exposures[0].get("game_id") == exposures[1].get("game_id"):
        return "DuplicateGameId"

    def opponents(exposure: Mapping[str, object]) -> list[str]:
        rows = exposure.get("seats")
        if not isinstance(rows, list):
            return []
        ordered = sorted(
            (row for row in rows if isinstance(row, Mapping) and type(row.get("seat")) is int),
            key=lambda row: int(row["seat"]),
        )
        return [str(row.get("deck_id")) for row in ordered if row.get("seat") != seat]

    if opponents(exposures[0]) != opponents(exposures[1]):
        return "OpponentMismatch"
    return None


def _arm_index(
    exposures: Sequence[GameExposure], deck_id: str
) -> tuple[dict[tuple[int, int, tuple[str, ...]], list[tuple[str, float]]], int, int]:
    """Finished games of one arm by (seed, seat, opponents) key; seedless games counted.

    A deck seated twice in one game counts at its lowest seat only, as everywhere in
    the Studio outcomes. Games without a recorded seed cannot pair and are counted
    in the second return value instead of being dropped silently.
    """
    index: dict[tuple[int, int, tuple[str, ...]], list[tuple[str, float]]] = {}
    seedless = 0
    conflicted = 0
    for game in exposures:
        own = sorted((s for s in game["seats"] if s["deck_id"] == deck_id), key=lambda s: s["seat"])
        if not own:
            continue
        if game["seed"] is None:
            seedless += 1
            continue
        seat = own[0]
        opponents = tuple(s["deck_id"] for s in game["seats"] if s["seat"] != seat["seat"])
        key = (game["seed"], seat["seat"], opponents)
        index.setdefault(key, []).append((game["game_id"], seat["win_credit"]))
    for key, games in list(index.items()):
        # One game recorded twice identically is one game; the same game_id with
        # two different credits is a conflict and never pairs (#2226).
        by_id: dict[str, set[float]] = {}
        for game_id, credit in games:
            by_id.setdefault(game_id, set()).add(credit)
        deduped = [
            (game_id, next(iter(credits)))
            for game_id, credits in by_id.items()
            if len(credits) == 1
        ]
        conflicted += sum(1 for credits in by_id.values() if len(credits) > 1)
        index[key] = sorted(deduped)
    return index, seedless, conflicted


def pair_exposures(
    exposures: Sequence[GameExposure], *, base_deck_id: str, variant_deck_id: str
) -> tuple[list[PairRecord], int, int, int]:
    """Pairs, unpaired base games, unpaired variant games, seedless games.

    Two games pair when seed, tested seat and the other seats' decks all agree.
    Duplicate keys within one arm pair off in game-id order; the rest are unpaired
    and reported, never silently dropped.
    """
    base_index, base_seedless, base_conflicted = _arm_index(exposures, base_deck_id)
    variant_index, variant_seedless, variant_conflicted = _arm_index(exposures, variant_deck_id)
    # One game id in both arms is one game, never a pair (#2226 S3): both
    # recordings are conflicted and unpaired, never credited twice.
    base_ids = {gid for games in base_index.values() for gid, _ in games}
    variant_ids = {gid for games in variant_index.values() for gid, _ in games}
    shared_ids = base_ids & variant_ids
    if shared_ids:
        for index, counter in ((base_index, "base"), (variant_index, "variant")):
            removed = 0
            for key, games in list(index.items()):
                kept = [(gid, credit) for gid, credit in games if gid not in shared_ids]
                removed += len(games) - len(kept)
                index[key] = kept
            if counter == "base":
                base_conflicted += removed
            else:
                variant_conflicted += removed
    pairs: list[PairRecord] = []
    unpaired_base, unpaired_variant = base_conflicted, variant_conflicted
    for key in sorted(set(base_index) | set(variant_index)):
        seed, seat, opponents = key
        base_games = base_index.get(key, [])
        variant_games = variant_index.get(key, [])
        for (base_id, base_credit), (variant_id, variant_credit) in zip(
            base_games, variant_games, strict=False
        ):
            pairs.append(
                {
                    "seed": seed,
                    "seat": seat,
                    "opponents": list(opponents),
                    "base_game_id": base_id,
                    "variant_game_id": variant_id,
                    "base_credit": base_credit,
                    "variant_credit": variant_credit,
                    "difference": variant_credit - base_credit,
                }
            )
        unpaired_base += len(base_games) - min(len(base_games), len(variant_games))
        unpaired_variant += len(variant_games) - min(len(base_games), len(variant_games))
    pairs.sort(key=lambda pair: (pair["seed"], pair["seat"], pair["opponents"]))
    return pairs, unpaired_base, unpaired_variant, base_seedless + variant_seedless


def _censoring_issues(
    *,
    censored: int,
    played: int,
    failed_base: int,
    failed_variant: int,
    max_censored_share: float,
) -> tuple[str | None, list[str]]:
    """Refusal reason and warnings when censoring spoils a comparison series."""
    warnings: list[str] = []
    reason: str | None = None
    if played > 0 and censored / played > max_censored_share:
        reason = "CENSORING_LIMIT"
        warnings.append(
            f"censored pair share {censored}/{played} ({censored / played:.1%}) "
            f"exceeds max_censored_share={max_censored_share:.1%}"
        )
    fail_p = sign_test_p_value(failed_base, failed_variant)
    if fail_p <= ASYMMETRIC_CENSORING_P_MAX:
        reason = reason or "ASYMMETRIC_CENSORING"
        warnings.append(
            f"one-sided censoring between arms (base failed {failed_base}, "
            f"variant failed {failed_variant}, sign test p={fail_p:.4f})"
        )
    return reason, warnings


def _check_provenance(
    exposures: Sequence[GameExposure], *, allow_mixed: bool
) -> tuple[dict[str, list[str]], list[str]]:
    """Collect provenance values across exposures and fail closed on mixed origins."""
    warnings: list[str] = []
    provenance: dict[str, list[str]] = {}
    for label, field, values in (
        (
            "engine commits",
            "engine_commit",
            sorted({v for v in (game["engine_commit"] for game in exposures) if v}),
        ),
        (
            "bridge jar hashes",
            "bridge_jar_sha256",
            sorted(
                {
                    str(v)
                    for game in exposures
                    if isinstance((v := game.get("bridge_jar_sha256")), str) and v
                }
            ),
        ),
        (
            "pilot versions",
            "pilot",
            sorted({v for v in (pilot_identity(game) for game in exposures) if v}),
        ),
        (
            "decision policies",
            "decision_policy",
            sorted({v for v in (game["decision_policy"] for game in exposures) if v}),
        ),
    ):
        provenance[field] = values
        if len(values) > 1:
            if not allow_mixed:
                raise ValueError(f"mixed {label} in one comparison: {', '.join(values)}")
            warnings.append(f"mixed {label} pooled: {', '.join(values)}")
    qual_values = sorted(
        {
            str(v)
            for game in exposures
            if isinstance((v := game.get("bridge_qualification_state")), str) and v
        }
    )
    provenance["bridge_qualification_state"] = qual_values
    if len(qual_values) > 1:
        if not allow_mixed:
            raise ValueError(
                f"mixed bridge qualification states in one comparison: {', '.join(qual_values)}"
            )
        warnings.append(f"mixed bridge qualification states pooled: {', '.join(qual_values)}")
    return provenance, warnings


def _build_paired_consistency_table(
    *,
    pairs_completed: int,
    pairs_censored: int,
    games_failed_base: int,
    games_failed_variant: int,
    seeds_completed_count: int,
    seeds_attempted_count: int,
    base_wins: float,
    variant_wins: float,
    base_rate: float | None,
    variant_rate: float | None,
    variant_only_wins: int,
    baseline_only_wins: int,
    discordant_share: float | None,
    tested_seats: Sequence[int] = (),
) -> dict[str, object]:
    total_pairs_considered = pairs_completed + pairs_censored
    seeds_denom = max(seeds_attempted_count, seeds_completed_count)
    base_ci = (
        wilson_score_interval(base_wins, pairs_completed, confidence=0.95)
        if pairs_completed > 0
        else None
    )
    variant_ci = (
        wilson_score_interval(variant_wins, pairs_completed, confidence=0.95)
        if pairs_completed > 0
        else None
    )
    discordant_count = variant_only_wins + baseline_only_wins
    rows: list[dict[str, object]] = [
        {
            "metric_id": "seed_blocks_completed",
            "label": (
                "Seed-Blöcke (gepaart & sitzrotiert)"
                if len(set(tested_seats)) > 1
                else "Seed-Blöcke (gepaart, fester Testsitz)"
            ),
            "origin_class": CONSISTENCY_ORIGIN_EXACT,
            "n": seeds_completed_count,
            "N": seeds_denom,
            "n_of_N": f"{seeds_completed_count}/{seeds_denom}" if seeds_denom > 0 else "unbekannt",
            "value": round(seeds_completed_count / seeds_denom, 4) if seeds_denom > 0 else None,
            "display": (
                f"{seeds_completed_count}/{seeds_denom} Seed-Blöcke"
                if seeds_denom > 0
                else "unbekannt"
            ),
            "is_time_to_event": False,
        },
        {
            "metric_id": "pairs_completed_vs_censored",
            "label": "Paare abgeschlossen vs. zensiert/fehlgeschlagen",
            "origin_class": CONSISTENCY_ORIGIN_ENGINE_PILOT_INDEPENDENT,
            "n": pairs_completed,
            "N": total_pairs_considered,
            "n_of_N": (
                f"{pairs_completed}/{total_pairs_considered}"
                if total_pairs_considered > 0
                else "unbekannt"
            ),
            "value": (
                round(pairs_completed / total_pairs_considered, 4)
                if total_pairs_considered > 0
                else None
            ),
            "display": (
                f"{pairs_completed}/{total_pairs_considered} abgeschlossen, "
                f"{pairs_censored} zensiert "
                f"(Fehler A: {games_failed_base}, B: {games_failed_variant})"
                if total_pairs_considered > 0
                else "unbekannt"
            ),
            "is_time_to_event": False,
        },
        {
            "metric_id": "base_win_rate",
            "label": "Basis-Siegrate A (95 %-Wilson-CI)",
            "origin_class": CONSISTENCY_ORIGIN_ENGINE_PILOT_DEPENDENT,
            "n": round(base_wins, 4),
            "N": pairs_completed,
            "n_of_N": f"{_fmt_win_count(base_wins)}/{pairs_completed}"
            if pairs_completed > 0
            else "unbekannt",
            "value": round(base_rate, 4) if base_rate is not None else None,
            "ci95": [base_ci[0], base_ci[1]] if base_ci is not None else None,
            "display": (
                f"{round(base_rate * 100.0, 1)} % [{round(base_ci[0] * 100.0, 1)} %; "
                f"{round(base_ci[1] * 100.0, 1)} %]"
                if base_rate is not None and base_ci is not None
                else "unbekannt"
            ),
            "is_time_to_event": False,
        },
        {
            "metric_id": "variant_win_rate",
            "label": "Varianten-Siegrate B (95 %-Wilson-CI)",
            "origin_class": CONSISTENCY_ORIGIN_ENGINE_PILOT_DEPENDENT,
            "n": round(variant_wins, 4),
            "N": pairs_completed,
            "n_of_N": f"{_fmt_win_count(variant_wins)}/{pairs_completed}"
            if pairs_completed > 0
            else "unbekannt",
            "value": round(variant_rate, 4) if variant_rate is not None else None,
            "ci95": [variant_ci[0], variant_ci[1]] if variant_ci is not None else None,
            "display": (
                f"{round(variant_rate * 100.0, 1)} % [{round(variant_ci[0] * 100.0, 1)} %; "
                f"{round(variant_ci[1] * 100.0, 1)} %]"
                if variant_rate is not None and variant_ci is not None
                else "unbekannt"
            ),
            "is_time_to_event": False,
        },
        {
            "metric_id": "discordant_pairs",
            "label": "Diskordante Paare (B vs. A)",
            "origin_class": CONSISTENCY_ORIGIN_ENGINE_PILOT_DEPENDENT,
            "n": discordant_count,
            "N": pairs_completed,
            "n_of_N": f"{discordant_count}/{pairs_completed}"
            if pairs_completed > 0
            else "unbekannt",
            "value": round(discordant_share, 4) if discordant_share is not None else None,
            "display": (
                f"{discordant_count}/{pairs_completed} "
                f"({variant_only_wins} B : {baseline_only_wins} A)"
                if pairs_completed > 0
                else "unbekannt"
            ),
            "is_time_to_event": False,
        },
    ]
    return build_consistency_table(rows)


def _winner_seats_of(game: GameExposure) -> list[int]:
    """Return 0-based winning seat indices from ``winner_seats`` or seat win credits."""
    raw = game.get("winner_seats")
    if isinstance(raw, list):
        return [int(s) for s in raw if isinstance(s, int)]
    winners: list[int] = []
    for seat_entry in game.get("seats") or []:
        if not isinstance(seat_entry, Mapping):
            continue
        seat_idx = seat_entry.get("seat")
        credit = seat_entry.get("win_credit")
        if isinstance(seat_idx, int) and isinstance(credit, (int, float)) and credit > 0:
            winners.append(seat_idx)
    return winners


def _format_pp_en(value: float) -> str:
    return f"{value:+.1f} pp"


def _format_pp_de(value: float) -> str:
    return f"{value:+.1f} Pp.".replace(".", ",")


def _format_p_value(value: float) -> str:
    if value < 0.0001:
        return "< 0.0001"
    return f"{value:.4f}".rstrip("0").rstrip(".")


def build_verdict(
    pairs: Sequence[PairRecord],
    *,
    budget_pairs: int | None,
    difference_pp: float | None,
    difference_ci95_pp: list[float] | None,
    decision_ci_pp: list[float] | None,
    detectable_difference_pp: float | None,
    standard_error: float | None,
    alpha: float,
    significance_level: float = DEFAULT_SIGNIFICANCE_LEVEL,
    censoring_blocker: str | None = None,
) -> ComparisonVerdict:
    """Build a symmetric 4-way verdict (BETTER / WORSE / NOT_DECIDABLE / NOT_EVALUABLE).

    Preserves statistical conservatism: a BETTER or WORSE verdict requires BOTH a two-sided
    interval strictly on one side of 0 (or zero-spread discordant seed sign test < alpha) AND
    direction agreement with the exact two-sided discordant test (``effective_p_value < alpha``).
    """
    n = len(pairs)
    n_of_n = f"{n}/{budget_pairs}" if budget_pairs is not None else str(n)
    eff_alpha = min(alpha, significance_level)
    y_pp = detectable_difference_pp

    if n == 0 or censoring_blocker is not None:
        if censoring_blocker == "CENSORING_LIMIT":
            detail_en = (
                f"{n_of_n} valid pairs · too many failed/censored games to evaluate reliably"
            )
            detail_de = f"{n_of_n} gültige Paare · zu viele fehlgeschlagene/zensierte Partien für eine Auswertung"
        elif censoring_blocker == "ASYMMETRIC_CENSORING":
            detail_en = f"{n_of_n} valid pairs · failures are uneven between base and variant (cannot evaluate)"
            detail_de = f"{n_of_n} gültige Paare · Ausfälle zwischen Basis und Variante sind ungleich verteilt"
        elif censoring_blocker is not None:
            detail_en = f"{n_of_n} valid pairs · evaluation blocked ({censoring_blocker})"
            detail_de = f"{n_of_n} gültige Paare · Auswertung blockiert ({censoring_blocker})"
        else:
            detail_en = f"{n_of_n} valid pairs completed · no completed pairs to evaluate"
            detail_de = (
                f"{n_of_n} gültige Paare abgeschlossen · keine abgeschlossenen Paare zur Auswertung"
            )
        return {
            "key": "NOT_EVALUABLE",
            "label_en": "Not evaluable",
            "label_de": "Nicht auswertbar",
            "detail_en": detail_en,
            "detail_de": detail_de,
            "pairs_completed": n,
            "budget_pairs": budget_pairs,
            "difference_pp": difference_pp,
            "difference_ci95_pp": difference_ci95_pp,
            "p_value": None,
            "y_pp": y_pp,
            "detectable_difference_pp": detectable_difference_pp,
            "alpha": round(eff_alpha, 6),
            "censoring_blocker": censoring_blocker,
        }

    clustered = [(pair["seed"], pair["difference"]) for pair in pairs]
    variant_only = sum(1 for pair in pairs if pair["difference"] > 0)
    baseline_only = sum(1 for pair in pairs if pair["difference"] < 0)
    sign_p = sign_test_p_value(variant_only, baseline_only)
    seed_nets: dict[int, float] = {}
    for pair in pairs:
        seed_nets[pair["seed"]] = seed_nets.get(pair["seed"], 0.0) + pair["difference"]
    seed_clusters = len(seed_nets)
    seeds_variant = sum(1 for net in seed_nets.values() if net > 0)
    seeds_base = sum(1 for net in seed_nets.values() if net < 0)
    seed_sign_p = sign_test_p_value(seeds_variant, seeds_base)
    cluster_t, cluster_df = cluster_t_statistic(clustered)
    eff_p = effective_p_value(
        sign_p=sign_p,
        variant_only=variant_only,
        baseline_only=baseline_only,
        pairs=n,
        seed_clusters=seed_clusters,
        cluster_t=cluster_t,
        cluster_df=cluster_df,
        difference=(difference_pp / 100.0 if difference_pp is not None else None),
    )

    ci95 = difference_ci95_pp
    ci_dec = decision_ci_pp if decision_ci_pp is not None else ci95
    key: VerdictKey = "NOT_DECIDABLE"
    p_val: float | None = eff_p

    if standard_error is None:
        # Without a seed-cluster SE (e.g. 1 seed with rotated seats), never leak unclustered sign_p.
        p_val = eff_p
        key = "NOT_DECIDABLE"
    elif standard_error == 0.0:
        p_val = max(eff_p, seed_sign_p)
        if (
            difference_pp is not None
            and difference_pp > 0.0
            and variant_only > baseline_only
            and seeds_variant > seeds_base
            and p_val < eff_alpha
        ):
            key = "BETTER"
        elif (
            difference_pp is not None
            and difference_pp < 0.0
            and baseline_only > variant_only
            and seeds_base > seeds_variant
            and p_val < eff_alpha
        ):
            key = "WORSE"
    else:
        strictly_pos = (
            ci95 is not None
            and ci95[0] > 0.0
            and ci_dec is not None
            and ci_dec[0] > 0.0
            and variant_only > baseline_only
        )
        strictly_neg = (
            ci95 is not None
            and ci95[1] < 0.0
            and ci_dec is not None
            and ci_dec[1] < 0.0
            and baseline_only > variant_only
        )
        if strictly_pos and eff_p < eff_alpha:
            key = "BETTER"
        elif strictly_neg and eff_p < eff_alpha:
            key = "WORSE"

    labels: dict[VerdictKey, tuple[str, str]] = {
        "BETTER": ("Better (variant beats base)", "Besser (Variante schlägt Basis)"),
        "WORSE": ("Worse (variant trails base)", "Schlechter (Variante hinter Basis)"),
        "NOT_DECIDABLE": ("Not decidable (inconclusive)", "Nicht entscheidbar (offen)"),
        "NOT_EVALUABLE": ("Not evaluable", "Nicht auswertbar"),
    }
    label_en, label_de = labels[key]

    parts_en = [f"{n_of_n} pairs"]
    parts_de = [f"{n_of_n} Paare"]
    if difference_pp is not None:
        parts_en.append(f"Δ {_format_pp_en(difference_pp)}")
        parts_de.append(f"Δ {_format_pp_de(difference_pp)}")
    if ci95 is not None:
        parts_en.append(f"95% CI [{ci95[0]:+.1f}; {ci95[1]:+.1f}] pp")
        ci_de = f"[{ci95[0]:+.1f}; {ci95[1]:+.1f}]".replace(".", ",")
        parts_de.append(f"95-%-KI {ci_de} Pp.")
    if p_val is not None:
        p_txt = _format_p_value(p_val)
        parts_en.append(f"p = {p_txt}")
        parts_de.append(f"p = {p_txt.replace('.', ',')}")
    if y_pp is not None and y_pp > 0:
        parts_en.append(f"detectable ≥ {y_pp:.1f} pp")
        parts_de.append(f"erkennbar ab {y_pp:.1f} Pp.".replace(".", ","))

    return {
        "key": key,
        "label_en": label_en,
        "label_de": label_de,
        "detail_en": " · ".join(parts_en),
        "detail_de": " · ".join(parts_de),
        "pairs_completed": n,
        "budget_pairs": budget_pairs,
        "difference_pp": difference_pp,
        "difference_ci95_pp": difference_ci95_pp,
        "p_value": p_val,
        "y_pp": y_pp,
        "detectable_difference_pp": detectable_difference_pp,
        "alpha": round(eff_alpha, 6),
        "censoring_blocker": None,
    }


def _summarize(
    pairs: Sequence[PairRecord],
    *,
    base_deck_id: str,
    variant_deck_id: str,
    threshold_pp: float,
    significance_level: float,
    alpha: float,
    exposures: Sequence[GameExposure],
    allow_mixed: bool,
    series: bool,
    audit_data_folder: Path | str | None = None,
    tested_seats: Sequence[int] = (),
    budget_pairs: int | None = None,
) -> tuple[PairedComparison, Answer | None]:
    """The comparison result over ``pairs`` and the decision at level ``alpha``.

    ``exposures`` are the finished games the pairs were built from; their engine
    commits, pilots and policies are the provenance of the result, and a mix of any
    of them refuses the comparison unless ``allow_mixed`` (a comparison across two
    pins or two pilots is not a comparison of two decks).
    """
    clustered = [(pair["seed"], pair["difference"]) for pair in pairs]
    interval, detectable, se = cluster_difference_stats(clustered)
    n = len(pairs)
    difference = sum(pair["difference"] for pair in pairs) / n if n else None
    base_rate = sum(pair["base_credit"] for pair in pairs) / n if n else None
    variant_rate = sum(pair["variant_credit"] for pair in pairs) / n if n else None
    variant_only = sum(1 for pair in pairs if pair["difference"] > 0)
    baseline_only = sum(1 for pair in pairs if pair["difference"] < 0)
    sign_p = sign_test_p_value(variant_only, baseline_only) if n else None
    # The same counts over the seed clusters: the net difference of each seed.
    # The seat rotations of one seed share a library shuffle, so in a zero-spread
    # look the seed — not the pair — is the independent unit; this is the
    # qualified standard of the engine lane (full_game_comparison, the
    # zero-spread confirmation in aggregate_comparison / effective_p_value).
    seed_nets: dict[int, float] = {}
    for pair in pairs:
        seed_nets[pair["seed"]] = seed_nets.get(pair["seed"], 0.0) + pair["difference"]
    seeds_variant = sum(1 for net in seed_nets.values() if net > 0)
    seeds_base = sum(1 for net in seed_nets.values() if net < 0)
    seed_sign_p = sign_test_p_value(seeds_variant, seeds_base) if n else None

    answer: Answer | None = None
    decision_ci: list[float] | None = None
    if difference is not None and se is not None:
        threshold = threshold_pp / 100.0
        if se == 0.0:
            # No spread between the seed clusters: the cluster t test has nothing
            # to stand on, so the sign test over the discordant seeds is the only
            # evidence there is. Seeds whose pairs cancel out are not discordant;
            # all-tied seeds give p = 1 and never decide.
            if seed_sign_p is not None and seed_sign_p < alpha:
                answer = "ABOVE" if difference > threshold else "NOT_ABOVE"
        else:
            df = len({seed for seed, _ in clustered}) - 1
            half = student_t_quantile(1.0 - alpha / 2.0, df) * se
            decision_ci = [_pp(difference - half), _pp(difference + half)]
            if difference - half > threshold:
                answer = "ABOVE"
            elif difference + half <= threshold:
                answer = "NOT_ABOVE"

    pair_games = {
        game_id for pair in pairs for game_id in (pair["base_game_id"], pair["variant_game_id"])
    }
    involved = [game for game in exposures if game["game_id"] in pair_games]
    provenance, warnings = _check_provenance(involved, allow_mixed=allow_mixed)
    # A pair never mixes table sizes (its key holds the other seats), but a logs folder may hold
    # pairs of several table sizes, each with its own base win rate: their differences are never
    # averaged into one answer unless allowed (#1694). An unknown size is not counted as one.
    sizes = sorted({size for size in (table_size_of(game) for game in involved) if size})
    if len(sizes) > 1:
        shown = ", ".join(str(size) for size in sizes)
        if not allow_mixed:
            raise ValueError(f"mixed table sizes in one comparison: {shown}")
        warnings.append(f"mixed table sizes pooled: {shown}")
    if any(game["engine_commit"] is None for game in involved):
        warnings.append("some paired games carry no engine commit")
    if any(not game.get("bridge_jar_sha256") for game in involved):
        warnings.append("some paired games carry no bridge jar sha256")
    if any(not pilot_identity(game) for game in involved):
        warnings.append("some paired games carry no pilot identity")
    qual_states = provenance["bridge_qualification_state"]
    if BRIDGE_AHEAD in qual_states:
        warnings.append(
            "paired games were produced with BRIDGE_AHEAD_OF_QUALIFICATION; "
            "not covered by the sealed qualification epoch"
        )
    resolved_table_size = sizes[0] if len(sizes) == 1 else None
    any_outside_seat_range = any(outside_qualified_seat_range(sz) for sz in sizes)
    if any_outside_seat_range:
        warnings.append(
            f"table size {', '.join(str(sz) for sz in sizes)} is outside the 4-seat sealed "
            "qualification range (SIMULATED_RESULT only; not covered by the sealed epoch)"
        )
    seat_fields = seat_qualification_fields(resolved_table_size)
    seat_range_qualified_val: bool | None = (
        False
        if any_outside_seat_range
        else (
            seat_fields["seat_range_qualified"]
            if isinstance(seat_fields["seat_range_qualified"], bool)
            else None
        )
    )
    outside_seat_val = any_outside_seat_range or bool(seat_fields["outside_qualified_seat_range"])
    qual_reason_val: str | None = (
        QUALIFICATION_REASON_OUTSIDE_SEAT_RANGE
        if outside_seat_val
        else (
            seat_fields["qualification_reason"]
            if isinstance(seat_fields["qualification_reason"], str)
            else None
        )
    )
    covered_by_sealed_epoch = (
        bool(involved)
        and not outside_seat_val
        and all(
            bool(game.get("covered_by_sealed_epoch"))
            and game.get("bridge_qualification_state") == BRIDGE_ALIGNED
            and bool(game.get("bridge_jar_sha256"))
            and not outside_qualified_seat_range(table_size_of(game))
            for game in involved
        )
    )
    pods: Counter[tuple[str, ...]] = Counter(tuple(pair["opponents"]) for pair in pairs)
    seat_curve = compute_seat_curve(
        [{"winner_seats": _winner_seats_of(game), "seed": game.get("seed")} for game in involved],
        table_size=resolved_table_size,
    )
    pilot_fps = sorted(
        {
            str(game["pilot_fingerprint"]).strip()
            for game in involved
            if isinstance(game.get("pilot_fingerprint"), str)
            and str(game["pilot_fingerprint"]).strip()
        }
    )
    fp_value = ", ".join(pilot_fps) if pilot_fps else None
    pods_labels = [
        ", ".join(pod) for pod, _ in sorted(pods.items(), key=lambda kv: (-kv[1], kv[0])) if pod
    ]
    # No recorded engine commit is unknown, never the current pin in
    # disguise (#2226 S3 G7); engine_pin_source names the difference.
    engine_ver = ", ".join(provenance["engine_commit"]) if provenance["engine_commit"] else None
    canonical_pin = canonical_xmage_engine_pin()
    if provenance["engine_commit"] == [canonical_pin]:
        engine_pin_source = "recorded"
    elif provenance["engine_commit"]:
        engine_pin_source = "recorded_differs_from_canonical"
    else:
        engine_pin_source = "canonical_current_unrecorded"
    omissions: Mapping[str, object] | None = None
    if audit_data_folder is not None and pair_games:
        from .pilot_audit import aggregate_series_omissions

        omissions = aggregate_series_omissions(audit_data_folder, sorted(pair_games))
    validity_block = build_validity_block(
        seat_curve=seat_curve,
        pilot_fingerprint=fp_value,
        pods=pods_labels or None,
        engine_version=engine_ver,
        pilot_omissions=omissions,
    )
    seeds_completed = sorted({pair["seed"] for pair in pairs})
    base_wins = sum(pair["base_credit"] for pair in pairs)
    variant_wins = sum(pair["variant_credit"] for pair in pairs)
    discordant_share_val = round((variant_only + baseline_only) / n, 6) if n else None
    consistency_table = _build_paired_consistency_table(
        pairs_completed=n,
        pairs_censored=0,
        games_failed_base=0,
        games_failed_variant=0,
        seeds_completed_count=len(seeds_completed),
        seeds_attempted_count=len(seeds_completed),
        base_wins=base_wins,
        variant_wins=variant_wins,
        base_rate=base_rate,
        variant_rate=variant_rate,
        variant_only_wins=variant_only,
        baseline_only_wins=baseline_only,
        discordant_share=discordant_share_val,
        tested_seats=tested_seats or sorted({pair["seat"] for pair in pairs}),
    )
    diff_pp_val = None if difference is None else _pp(difference)
    diff_ci95_val = None if interval is None else [_pp(interval.low), _pp(interval.high)]
    detectable_pp_val = None if detectable is None else _pp(detectable)
    verdict = build_verdict(
        pairs,
        budget_pairs=budget_pairs,
        difference_pp=diff_pp_val,
        difference_ci95_pp=diff_ci95_val,
        decision_ci_pp=decision_ci,
        detectable_difference_pp=detectable_pp_val,
        standard_error=se,
        alpha=alpha,
        significance_level=significance_level,
    )
    result: PairedComparison = {
        "schema": SCHEMA,
        "data_class": DATA_CLASS,
        "estimand": ESTIMAND,
        "status": "NO_PAIRS" if n == 0 else ("DECIDED" if answer else "NOT_DECIDED"),
        "answer": answer,
        "stop_reason": "NO_PAIRS" if n == 0 else ("DECIDED_" + answer if answer else "SINGLE_LOOK"),
        "base_deck_id": base_deck_id,
        "variant_deck_id": variant_deck_id,
        "question": {
            "threshold_pp": threshold_pp,
            "significance_level": significance_level,
            "method": _METHOD_SERIES if series else _METHOD_LOGS,
        },
        "pairs_completed": n,
        "pairs_censored": 0,
        "unpaired_base": 0,
        "unpaired_variant": 0,
        "games_failed_base": 0,
        "games_failed_variant": 0,
        "failure_classes": {"base": {}, "variant": {}},
        "base_rate": None if base_rate is None else round(base_rate, 6),
        "variant_rate": None if variant_rate is None else round(variant_rate, 6),
        "difference_pp": diff_pp_val,
        "difference_ci95_pp": diff_ci95_val,
        "decision_alpha": round(alpha, 6) if n else None,
        "decision_level_pct": round((1.0 - alpha) * 100.0, 4) if n else None,
        "decision_ci_pp": decision_ci,
        "detectable_difference_pp": detectable_pp_val,
        "variant_only_wins": variant_only,
        "baseline_only_wins": baseline_only,
        "tied_pairs": n - variant_only - baseline_only,
        "discordant_share": discordant_share_val,
        "discordant_share_if_independent": (
            None
            if base_rate is None or variant_rate is None
            else round(base_rate * (1 - variant_rate) + variant_rate * (1 - base_rate), 6)
        ),
        "sign_test_p_value": None if sign_p is None else round(sign_p, 6),
        # Forward the exact statistic already used above. Never infer it from rounded pair p.
        "seed_sign_test": (
            {
                "discordant": seeds_variant + seeds_base,
                "completed": len(seed_nets),
                "p_value": seed_sign_p,
            }
            if se == 0.0 and seed_sign_p is not None
            else None
        ),
        "seeds": [],
        "seeds_completed": seeds_completed,
        "pods": [
            {"opponents": list(pod), "pairs": count}
            for pod, count in sorted(pods.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "tested_seats": sorted({pair["seat"] for pair in pairs}),
        "engine_commits": provenance["engine_commit"],
        "bridge_jar_sha256s": provenance["bridge_jar_sha256"],
        "bridge_qualification_states": qual_states,
        "covered_by_sealed_epoch": covered_by_sealed_epoch,
        "qualified_table_size": int(str(seat_fields["qualified_table_size"])),
        "seat_range_qualified": seat_range_qualified_val,
        "outside_qualified_seat_range": outside_seat_val,
        "qualification_reason": qual_reason_val,
        "verdict": verdict,
        "pilots": provenance["pilot"],
        "decision_policies": provenance["decision_policy"],
        "engine_pin": canonical_pin,
        "engine_pin_source": engine_pin_source,
        "plan_units": [],
        "identity_acceptance": summarize_identity_evidence(
            [], legacy=True, legacy_reason="no plan-bound identity check in this summary"
        ),
        "looks_planned": 1,
        "looks_used": 1,
        "pairs_played": n,
        "execution": {},
        "validity_block": validity_block,
        "consistency_table": consistency_table,
        "warnings": warnings,
        "pairs": list(pairs),
    }
    return result, answer


def run_comparison_series(
    *,
    base_deck_id: str,
    variant_deck_id: str,
    seeds: Sequence[int],
    tested_seats: Sequence[int],
    budget_pairs: int,
    look_every_pairs: int,
    threshold_pp: float = DEFAULT_THRESHOLD_PP,
    significance_level: float = DEFAULT_SIGNIFICANCE_LEVEL,
    max_censored_share: float = DEFAULT_MAX_CENSORED_SHARE,
    allow_mixed: bool = False,
    play: PairPlayer,
    execution: Mapping[str, object] | None = None,
    audit_data_folder: Path | str | None = None,
    on_look: LookObserver | None = None,
    opponent_ids: Sequence[str] | None = None,
    expected_revision_ids: Mapping[str, str | None] | None = None,
    expected_deck_hashes: Mapping[str, str | None] | None = None,
    expected_opponent_revision_ids: Mapping[str, str | None] | None = None,
    expected_opponent_deck_hashes: Mapping[str, str | None] | None = None,
    expected_engine_commit: str | None = None,
    expected_bridge_jar_sha256: str | None = None,
    expected_bridge_qualification_state: str | None = None,
    expected_pilot: str | None = None,
    expected_decision_policy: str | None = None,
    series_id: str | None = None,
    identity_legacy: bool = False,
    expected_game_keys: Callable[[str, int, int], str | None] | None = None,
    look_design: LookDesign = LEGACY_DESIGN,
    on_reset_look: Callable[[], None] | None = None,
) -> PairedComparison:
    """Play a paired series that stops by itself once the question is answered.

    ``play(arm, seed, seat)`` plays one game of one arm and reports its exposure
    (``None`` when the game failed or did not finish: the pair is censored). Units
    run seed by seed, seat by seat, base before variant, exactly the pod grouping
    of the engine lane's ``plan_comparison_cases``. Looks sit at fixed cumulative
    pair counts (``sequential_look_seed_counts`` over the budget); the level of a
    look comes from ``look_design`` (default: the union design of series stored before
    #2490; new series pass the design their plan names). The series ends at the first
    deciding look (unless censoring exceeds ``max_censored_share`` or is one-sided across
    arms), at a look its futility rule ends (``NOT_DECIDED``, stop reason ``FUTILITY``),
    else at the budget with ``NOT_DECIDED``.

    ``on_look`` (optional) receives a ``LookSnapshot`` after every planned look: a deep copy of
    that look's summary, so the observer can neither change the series nor see its live state.
    The result, the statistics, the look levels and the stop rule are the same with and without
    it; an exception raised by the observer is swallowed (the series must not depend on it).

    Every game is plan-bound identity-checked before credit (#2226,
    ``validate_played_game``). Production callers pass ``opponent_ids`` (and the
    arms' expected revision ids / deck hashes when the job refs carry them), so
    the opponent seats must be exactly the planned rotation; omitting
    ``opponent_ids`` is the documented legacy path for callers that never
    recorded the pod, where opponents are bound only cross-arm.

    When the player finds that a copied game was wrong (``DerivationRefuted``, #2523), the
    series is counted again from its first pair; the player then plays every game.
    """
    arguments = dict(locals())
    if base_deck_id == variant_deck_id:
        raise ValueError("base and variant must be two different decks")
    if budget_pairs < MIN_BUDGET_PAIRS:
        raise ValueError(f"budget_pairs must be at least {MIN_BUDGET_PAIRS}")
    if budget_pairs > MAX_BUDGET_PAIRS:
        raise ValueError(f"budget_pairs must be at most {MAX_BUDGET_PAIRS}")
    if look_every_pairs < 1:
        raise ValueError("look_every_pairs must be at least 1")
    if not 0.0 < significance_level < 1.0:
        raise ValueError("significance_level must be within (0, 1)")
    if not 0.0 <= max_censored_share <= 1.0:
        raise ValueError("max_censored_share must be within [0, 1]")
    if not seeds or not tested_seats:
        raise ValueError("seeds and tested_seats must not be empty")
    if len(set(seeds)) != len(seeds):
        raise ValueError("seeds must be unique (a repeated seed would double-count its pairs)")
    table_size = len(opponent_ids) + 1 if opponent_ids is not None else None
    if len(set(tested_seats)) != len(tested_seats) or any(
        type(seat) is not int or seat < 0 or (table_size is not None and seat >= table_size)
        for seat in tested_seats
    ):
        raise ValueError(
            "tested_seats must be unique seats of the table "
            f"(got {list(tested_seats)}, table size {table_size})"
        )
    units = ordered_plan_units(seeds, tested_seats, budget_pairs)
    look_counts = sequential_look_seed_counts(budget_pairs, look_every_pairs)
    alphas = look_levels(look_design, significance_level, look_counts)
    futile = False
    power_left: float | None = None

    pairs: list[PairRecord] = []
    exposures: list[GameExposure] = []
    censored = 0
    failed: Counter[str] = Counter()
    failure_classes: dict[str, Counter[str]] = {"base": Counter(), "variant": Counter()}
    misseated = 0
    answer: Answer | None = None
    looks_used = 0
    attempted = 0
    attempted_seeds: list[int] = []
    seen_game_ids: set[str] = set()
    evidences: list[dict[str, object]] = []
    result_blockers: set[str] = set()
    reused: list[dict[str, object]] = []
    for index, (seed, seat) in enumerate(units):
        attempted_seeds.append(seed)
        played: dict[str, PlayedGame] = {}
        credits: dict[str, float | None] = {}
        for arm, deck_id in (("base", base_deck_id), ("variant", variant_deck_id)):
            try:
                game = play(arm, seed, seat)
            except DerivationRefuted:
                if on_reset_look is not None:
                    on_reset_look()
                return run_comparison_series(**arguments)
            played[arm] = game
            expected_game_id = f"{series_id}-{arm}-s{seed}-t{seat}" if series_id else None
            expected_game_key = (
                expected_game_keys(arm, seed, seat) if expected_game_keys is not None else None
            )
            credit, problem = validate_played_game(
                game,
                seed=seed,
                seat=seat,
                deck_id=deck_id,
                opponent_ids=opponent_ids,
                expected_revision_id=(expected_revision_ids or {}).get(arm),
                expected_deck_hash=(expected_deck_hashes or {}).get(arm),
                expected_opponent_revision_ids=expected_opponent_revision_ids,
                expected_opponent_deck_hashes=expected_opponent_deck_hashes,
                expected_engine_commit=expected_engine_commit,
                expected_bridge_jar_sha256=expected_bridge_jar_sha256,
                expected_bridge_qualification_state=expected_bridge_qualification_state,
                expected_pilot=expected_pilot,
                expected_decision_policy=expected_decision_policy,
                expected_game_id=expected_game_id,
                expected_game_key=expected_game_key,
            )
            evidences.append(
                identity_evidence(
                    game,
                    seat=seat,
                    expected_deck_id=deck_id,
                    expected_seed=seed,
                    expected_opponent_ids=opponent_ids,
                    expected_revision_id=(expected_revision_ids or {}).get(arm),
                    expected_deck_hash=(expected_deck_hashes or {}).get(arm),
                    expected_opponent_revision_ids=expected_opponent_revision_ids,
                    expected_opponent_deck_hashes=expected_opponent_deck_hashes,
                    expected_engine_commit=expected_engine_commit,
                    expected_bridge_jar_sha256=expected_bridge_jar_sha256,
                    expected_bridge_qualification_state=expected_bridge_qualification_state,
                    expected_pilot=expected_pilot,
                    expected_decision_policy=expected_decision_policy,
                    expected_game_id=expected_game_id,
                    expected_game_key=expected_game_key,
                )
            )
            exposure = game.get("exposure")
            if problem is None and isinstance(exposure, Mapping):
                game_id = str(exposure.get("game_id"))
                if game_id in seen_game_ids:
                    credit, problem = None, "DuplicateGameId"
                else:
                    seen_game_ids.add(game_id)
                    exposures.append(exposure)
                    _check_provenance(exposures, allow_mixed=allow_mixed)
            if problem is not None:
                # The pairing plan was not played as recorded (wrong seed, deck,
                # opponents, credit, or exposure beside a failure): censor loudly.
                if problem == "Misseated":
                    misseated += 1
                failed[arm] += 1
                failure_classes[arm][problem] += 1
                result_blockers.add(problem)
            credits[arm] = credit
        if credits["base"] is not None and credits["variant"] is not None:
            pair_problem = _pair_identity_problem(played["base"], played["variant"], seat)
            if pair_problem is not None:
                result_blockers.add(pair_problem)
                for arm in ARMS:
                    failed[arm] += 1
                    failure_classes[arm][pair_problem] += 1
                    credits[arm] = None
        if credits["base"] is None or credits["variant"] is None:
            censored += 1
        else:
            base_exposure = played["base"]["exposure"]
            variant_exposure = played["variant"]["exposure"]
            if base_exposure is None or variant_exposure is None:
                censored += 1  # unreachable: both credits came from these exposures
                result_blockers.add("MissingCounterpart")
            else:
                if played["base"].get("source") == "reused":
                    reused.append(
                        {
                            "seed": seed,
                            "seat": seat,
                            "source_game_id": played["base"].get("reused_from_game_id"),
                            "source_series_id": played["base"].get("reused_from_series_id"),
                            "game_key": played["base"].get("game_key"),
                        }
                    )
                pair: PairRecord = {
                    "seed": seed,
                    "seat": seat,
                    "opponents": [
                        row["deck_id"]
                        for row in sorted(base_exposure["seats"], key=lambda r: r["seat"])
                        if row["seat"] != seat
                    ],
                    "base_game_id": base_exposure["game_id"],
                    "variant_game_id": variant_exposure["game_id"],
                    "base_credit": credits["base"],
                    "variant_credit": credits["variant"],
                    "difference": credits["variant"] - credits["base"],
                }
                if played["variant"].get("source") == "derived":
                    pair["variant_source"] = "derived"
                pairs.append(pair)
        attempted = index + 1
        if attempted in look_counts:
            looks_used += 1
            look_summary, answer = _summarize(
                pairs,
                base_deck_id=base_deck_id,
                variant_deck_id=variant_deck_id,
                threshold_pp=threshold_pp,
                significance_level=significance_level,
                alpha=alphas[looks_used - 1],
                exposures=exposures,
                allow_mixed=allow_mixed,
                series=True,
                tested_seats=tested_seats,
                budget_pairs=budget_pairs,
            )
            blocker_reason, _ = _censoring_issues(
                censored=censored,
                played=attempted,
                failed_base=failed["base"],
                failed_variant=failed["variant"],
                max_censored_share=max_censored_share,
            )
            if blocker_reason is not None:
                look_summary["verdict"] = build_verdict(
                    pairs,
                    budget_pairs=budget_pairs,
                    difference_pp=look_summary["difference_pp"],
                    difference_ci95_pp=look_summary["difference_ci95_pp"],
                    decision_ci_pp=look_summary["decision_ci_pp"],
                    detectable_difference_pp=look_summary["detectable_difference_pp"],
                    standard_error=cluster_difference_stats(
                        [(pair["seed"], pair["difference"]) for pair in pairs]
                    )[2],
                    alpha=alphas[looks_used - 1],
                    significance_level=significance_level,
                    censoring_blocker=blocker_reason,
                )
            look_summary["plan_units"] = [[seed, seat] for seed, seat in units]
            look_summary["identity_acceptance"] = summarize_identity_evidence(
                evidences,
                legacy=identity_legacy,
                legacy_reason="resumed legacy series" if identity_legacy else None,
                pairs_accepted=len(pairs),
                result_blockers=result_blockers,
            )
            if on_look is not None:
                _label_derived_games(look_summary, play, pairs)
                _notify_look(
                    on_look,
                    look_summary,
                    look_index=looks_used,
                    looks_planned=len(look_counts),
                    look_alpha=alphas[looks_used - 1],
                    attempted=attempted,
                    censored=censored,
                    failed=failed,
                    failure_classes=failure_classes,
                    blocker_reason=blocker_reason,
                    decides=answer is not None and blocker_reason is None,
                )
            if answer is not None and blocker_reason is None:
                break
            if blocker_reason is None:
                clustered = [(pair["seed"], pair["difference"]) for pair in pairs]
                power_left = futility_power(
                    look_design,
                    difference=(
                        sum(diff for _, diff in clustered) / len(clustered) if clustered else None
                    ),
                    standard_error=cluster_difference_stats(clustered)[2],
                    threshold=threshold_pp / 100.0,
                    pairs=attempted,
                    budget=budget_pairs,
                    seeds=len({seed for seed, _ in clustered}),
                    final_level=alphas[-1],
                )
                if power_left is not None and power_left < FUTILITY_POWER:
                    futile = True
                    break
    final_alpha = alphas[looks_used - 1] if looks_used else significance_level
    result, _ = _summarize(
        pairs,
        base_deck_id=base_deck_id,
        variant_deck_id=variant_deck_id,
        threshold_pp=threshold_pp,
        significance_level=significance_level,
        alpha=final_alpha,
        exposures=exposures,
        allow_mixed=allow_mixed,
        series=True,
        audit_data_folder=audit_data_folder,
        tested_seats=tested_seats,
        budget_pairs=budget_pairs,
    )
    if result.get("seat_range_qualified") is None and opponent_ids:
        planned_table_size = 1 + len(opponent_ids)
        planned_seat_fields = seat_qualification_fields(planned_table_size)
        result["qualified_table_size"] = int(str(planned_seat_fields["qualified_table_size"]))
        result["seat_range_qualified"] = (
            planned_seat_fields["seat_range_qualified"]
            if isinstance(planned_seat_fields["seat_range_qualified"], bool)
            else None
        )
        result["outside_qualified_seat_range"] = bool(
            planned_seat_fields["outside_qualified_seat_range"]
        )
        result["qualification_reason"] = (
            planned_seat_fields["qualification_reason"]
            if isinstance(planned_seat_fields["qualification_reason"], str)
            else None
        )
        if result["outside_qualified_seat_range"]:
            result["covered_by_sealed_epoch"] = False
    result["pairs_censored"] = censored
    result["games_failed_base"] = failed["base"]
    result["games_failed_variant"] = failed["variant"]
    result["failure_classes"] = {
        arm: dict(sorted(counts.items())) for arm, counts in failure_classes.items()
    }
    result["seeds"] = sorted(set(attempted_seeds))
    result["looks_planned"] = len(look_counts)
    result["looks_used"] = looks_used
    if look_design.design_id == EXACT:
        result["question"]["method"] = _METHOD_SERIES_EXACT
        result["look_design"] = {
            **look_design.to_dict(),
            "look_counts": list(look_counts),
            "levels": list(alphas),
            "futility_power": None if power_left is None else round(power_left, 4),
        }
    result["pairs_played"] = attempted
    result["consistency_table"] = _build_paired_consistency_table(
        pairs_completed=result["pairs_completed"],
        pairs_censored=censored,
        games_failed_base=failed["base"],
        games_failed_variant=failed["variant"],
        seeds_completed_count=len(result["seeds_completed"]),
        seeds_attempted_count=len(result["seeds"]),
        base_wins=sum(pair["base_credit"] for pair in pairs),
        variant_wins=sum(pair["variant_credit"] for pair in pairs),
        base_rate=result["base_rate"],
        variant_rate=result["variant_rate"],
        variant_only_wins=result["variant_only_wins"],
        baseline_only_wins=result["baseline_only_wins"],
        discordant_share=result["discordant_share"],
        tested_seats=tested_seats,
    )
    if misseated:
        result["warnings"].append(
            f"{misseated} finished game(s) did not seat the compared deck at the tested seat"
        )
    blocker_reason, blocker_warnings = _censoring_issues(
        censored=censored,
        played=attempted,
        failed_base=failed["base"],
        failed_variant=failed["variant"],
        max_censored_share=max_censored_share,
    )
    if blocker_reason is not None:
        result["warnings"].extend(blocker_warnings)
        if result["pairs_completed"] > 0:
            result["status"] = "NOT_DECIDED"
            result["answer"] = None
            result["stop_reason"] = blocker_reason
        result["verdict"] = build_verdict(
            pairs,
            budget_pairs=budget_pairs,
            difference_pp=result["difference_pp"],
            difference_ci95_pp=result["difference_ci95_pp"],
            decision_ci_pp=result["decision_ci_pp"],
            detectable_difference_pp=result["detectable_difference_pp"],
            standard_error=cluster_difference_stats(
                [(pair["seed"], pair["difference"]) for pair in pairs]
            )[2],
            alpha=final_alpha,
            significance_level=significance_level,
            censoring_blocker=blocker_reason,
        )
    elif result["status"] == "DECIDED":
        result["stop_reason"] = "DECIDED_" + str(result["answer"])
    elif result["status"] == "NOT_DECIDED":
        result["stop_reason"] = FUTILITY_STOP if futile else "BUDGET_EXHAUSTED"
    _label_derived_games(result, play, pairs)
    result["plan_units"] = [[seed, seat] for seed, seat in units]
    result["identity_bindings"] = {
        "schema": "paired-bindings-v1",
        "series_id": series_id,
        "base_deck_id": base_deck_id,
        "variant_deck_id": variant_deck_id,
        "opponent_deck_ids": list(opponent_ids or ()),
        "expected_revision_ids": dict(expected_revision_ids or {}),
        "expected_deck_hashes": dict(expected_deck_hashes or {}),
        "expected_opponent_revision_ids": dict(expected_opponent_revision_ids or {}),
        "expected_opponent_deck_hashes": dict(expected_opponent_deck_hashes or {}),
        "pairs": copy.deepcopy(pairs),
        "reused": reused,
    }
    result["identity_acceptance"] = summarize_identity_evidence(
        evidences,
        legacy=identity_legacy,
        legacy_reason="resumed legacy series" if identity_legacy else None,
        pairs_accepted=len(pairs),
        result_blockers=result_blockers,
    )
    if result["identity_acceptance"]["status"] != "VERIFIED":
        result["warnings"].append(
            "identity acceptance "
            f"{result['identity_acceptance']['status']} "
            f"(missing: {', '.join(result['identity_acceptance']['missing']) or '-'}; "  # type: ignore[arg-type]
            f"mismatched: {', '.join(result['identity_acceptance']['mismatched']) or '-'}; "  # type: ignore[arg-type]
            f"rejected: {', '.join(sorted(result_blockers)) or '-'}): "
            "not eligible for qualified exact-revision acceptance"
        )
    result["execution"] = {
        "mode": "series",
        "executor": "studio-paired-comparison-1",
        **dict(execution or {}),
    }
    return result


def _label_derived_games(
    summary: PairedComparison, play: PairPlayer, pairs: Sequence[PairRecord]
) -> None:
    """Say how many of ``pairs`` have a copied variant game, in figures and in words (#2523)."""
    if not isinstance(play, WindowPlayer):
        return
    summary["derived_games"] = play.derived_games_summary(pairs)
    note = derived_games_note(summary["derived_games"])
    if note is not None:
        summary["warnings"].append(note)


def _notify_look(
    on_look: LookObserver,
    look_summary: PairedComparison,
    *,
    look_index: int,
    looks_planned: int,
    look_alpha: float,
    attempted: int,
    censored: int,
    failed: Counter[str],
    failure_classes: Mapping[str, Counter[str]],
    blocker_reason: str | None,
    decides: bool,
) -> None:
    """Hand a copy of one look to the observer; whatever the observer does stays out of the series.

    A look's ``_summarize`` result carries single-look defaults for the series fields (censoring,
    failures, looks used, stop reason); they are set to the series state at this look. Nothing of
    this reaches the series result: the observer gets a deep copy.
    """
    snapshot = copy.deepcopy(look_summary)
    snapshot["pairs_censored"] = censored
    snapshot["games_failed_base"] = failed["base"]
    snapshot["games_failed_variant"] = failed["variant"]
    snapshot["failure_classes"] = {
        arm: dict(sorted(counts.items())) for arm, counts in failure_classes.items()
    }
    snapshot["looks_planned"] = looks_planned
    snapshot["looks_used"] = look_index
    snapshot["pairs_played"] = attempted
    snapshot["stop_reason"] = "LOOK_INTERIM"
    look: LookSnapshot = {
        **snapshot,
        "look_index": look_index,
        "look_alpha": look_alpha,
        "pairs_attempted": attempted,
        "censoring_blocker": blocker_reason,
        "look_decides": decides,
    }
    # An observer must never change or stop the series — not even by raising the series' own
    # cancellation error. Cancellation reaches a series only through the job's cancel path
    # (the play loop's cancel_error_factory), never through an observer.
    try:
        on_look(look)
    except Exception:
        return


def _summary_to_played_game(summary: Mapping[str, object]) -> PlayedGame:
    if summary.get("status") != "finished":
        failure = summary.get("failure_class")
        return {
            "exposure": None,
            "failure_class": failure if isinstance(failure, str) else "Failed",
        }
    log = summary.get("log")
    exposure = game_exposures(log) if isinstance(log, str) else None
    if exposure is None:
        return {"exposure": None, "failure_class": "UnfinishedLog"}
    return {"exposure": exposure, "failure_class": None}


def recorded_game_player(
    data_folder: str | Path,
    *,
    series_id: str,
    base_deck: RulesDeckInput,
    variant_deck: RulesDeckInput,
    opponents: Sequence[RulesDeckInput],
    paths_by_deck_id: Mapping[str, Path],
) -> PairPlayer:
    """A :data:`PairPlayer` that plays real recorded games on the Studio engine path.

    The table of a game is ``pod_decks`` of the engine lane: the contender sits in
    the tested seat, the opponents keep their order around it, so a pair differs
    only in the tested seat. Each game is one recorded game (``play_recorded_game``)
    and its exposure is read back from its log, exactly as the outcomes read logs.
    """
    from .play import play_recorded_game

    contenders = {"base": base_deck, "variant": variant_deck}

    def play(arm: str, seed: int, seat: int) -> PlayedGame:
        ordered = pod_decks(contenders[arm], opponents, seat + 1)
        paths = [paths_by_deck_id[deck.deck_id] for deck in ordered]
        game_id = f"{series_id}-{arm}-s{seed}-t{seat}"
        summary = play_recorded_game(data_folder, paths, seed=seed, game_id=game_id)
        return _summary_to_played_game(summary)

    return play


def plan_look_window_chunks(
    units: Sequence[tuple[int, int]],
    *,
    workers: int,
    games_per_jvm: int,
) -> list[tuple[str, int, list[int]]]:
    """Group one O'Brien-Fleming look window into `(arm, seat, seeds)` chunks for parallel JVMs.

    Every game in one chunk shares the exact same ordered deck list, so one bridge JVM
    (``play_batch``) can play multiple seeds sequentially while distinct chunks run across
    ``workers`` threads.
    """
    if not units:
        return []
    seats_seen: list[int] = []
    for _seed, seat in units:
        if seat not in seats_seen:
            seats_seen.append(seat)
    total_games = len(ARMS) * len(units)
    worker_count = max(1, int(workers))
    batch_cap = max(1, int(games_per_jvm))
    chunk_cap = max(1, min(batch_cap, -(-total_games // worker_count)))
    chunks: list[tuple[str, int, list[int]]] = []
    for arm in ARMS:
        for seat in seats_seen:
            seat_seeds = [seed for seed, u_seat in units if u_seat == seat]
            for start in range(0, len(seat_seeds), chunk_cap):
                chunks.append((arm, seat, seat_seeds[start : start + chunk_cap]))
    return chunks


#: Games per worker that may be started before their look window is asked for (#2492).
_AHEAD = 4


class _Derivation:
    """Which variant games of a series are copied from the base game, and the repeats (#2523).

    Nothing of it is stored: a resumed series finds the same answers in its logs again.
    """

    def __init__(self, rule: SwapRule | str) -> None:
        self.rule = rule
        self.refuted_by: str | None = None
        self.refuted_reason: str | None = None
        self.checked = 0
        self.failed = 0
        self.copied = 0
        #: Copies standing in for a game right now; refuted ones are played and leave the count.
        self.given = 0
        self._transcripts: dict[str, str | None] = {}

    @property
    def active(self) -> bool:
        return isinstance(self.rule, SwapRule) and self.refuted_by is None

    def transcript(self, games_dir: Path, base: PlayedGame, seat: int) -> str | None:
        """The transcript hash of a base game whose variant game may be copied, else ``None``."""
        exposure = base.get("exposure")
        if exposure is None or not isinstance(self.rule, SwapRule):
            return None
        game_id = exposure["game_id"]
        if game_id not in self._transcripts:
            log = games_dir / f"{game_id}.jsonl.gz"
            self._transcripts[game_id] = transcript_if_untouched(log, seat, self.rule)
        return self._transcripts[game_id]

    def wants_repeat(self) -> bool:
        """The first and then every tenth game that could be copied is played instead."""
        return (self.checked + self.copied) % SPOT_CHECK_EVERY == 0

    def compare(self, games_dir: Path, expected: str, variant_game_id: str) -> None:
        """Compare a variant game that was played although it could have been copied."""
        actual = played_transcript(games_dir / f"{variant_game_id}.jsonl.gz")
        if actual != expected:
            self.failed += 1
            if self.refuted_by is None:
                self.refuted_by = variant_game_id
                self.refuted_reason = "missing_log" if actual is None else "hash_mismatch"

    def summary(self, pairs: Sequence[PairRecord]) -> dict[str, object]:
        return {
            "enabled": isinstance(self.rule, SwapRule),
            "disabled_reason": self.rule if isinstance(self.rule, str) else None,
            "derived_count": sum(pair.get("variant_source") == "derived" for pair in pairs),
            "total_variant_games": len(pairs),
            "spot_check_every": SPOT_CHECK_EVERY,
            "spot_checks_verified": self.checked - self.failed,
            "spot_checks_failed": self.failed,
            "refuted_by_game_id": self.refuted_by,
            "refuted_reason": self.refuted_reason,
        }


def derived_games_note(summary: Mapping[str, object] | None) -> str | None:
    """The sentence a result with copied games, or with a failed repeat, carries."""
    if summary is None:
        return None
    if summary["spot_checks_failed"]:
        if summary.get("refuted_reason") == "missing_log":
            return (
                f"Abgeleitete Partien verworfen: {summary['refuted_by_game_id']} konnte beim "
                "Nachspielen nicht geprüft werden (Protokoll fehlt oder Partie unvollständig); "
                "alle Partien der Serie sind gespielt (#2523)"
            )
        return (
            f"Abgeleitete Partien verworfen: {summary['refuted_by_game_id']} lief beim Nachspielen "
            "anders als vorhergesagt; alle Partien der Serie sind gespielt (#2523)"
        )
    if summary["derived_count"]:
        return (
            f"{summary['derived_count']} von {summary['total_variant_games']} Partien der Variante "
            "sind abgeleitet, nicht gespielt: Die getauschten Karten kamen im Grunddeck-Spiel nicht "
            f"vor. {summary['spot_checks_verified']} solche Partien wurden nachgespielt, alle gleich"
            " (#2523)"
        )
    return None


class WindowPlayer:
    """The :data:`PairPlayer` of ``parallel_window_player``, with the pool it owns.

    ``close`` ends the worker processes (and their bridge JVMs) of a series that plays on
    long-lived JVMs; without a pool it does nothing. Call it when the series is over.
    """

    def __init__(
        self,
        play: PairPlayer,
        pool_holder: list[GamePool],
        *,
        reuse_summary_fn: Callable[[], dict[str, object] | None] | None = None,
        expected_game_key_fn: Callable[[str, int, int], str | None] | None = None,
        derivation: _Derivation | None = None,
    ) -> None:
        self._derivation = derivation
        self._play = play
        self._pool_holder = pool_holder
        self._reuse_summary_fn = reuse_summary_fn
        self._expected_game_key_fn = expected_game_key_fn

    def expected_game_key(self, arm: str, seed: int, seat: int) -> str | None:
        """The plan-bound game key of one unit, or None before the series is planned.

        A reused baseline game verifies only against this key (#2226); an
        unplanned unit has no binding and stays UNKNOWN, never VERIFIED.
        """
        if self._expected_game_key_fn is None:
            return None
        return self._expected_game_key_fn(arm, seed, seat)

    def __call__(self, arm: str, seed: int, seat: int) -> PlayedGame:
        return self._play(arm, seed, seat)

    def pool_summary(self) -> dict[str, object] | None:
        """What the worker pool did (n of N games, each JVM life), or ``None`` without one."""
        return self._pool_holder[0].summary() if self._pool_holder else None

    def baseline_reuse_summary(self) -> dict[str, object] | None:
        """Baseline game reuse provenance and spot-check counts (#1589), or ``None`` if off."""
        return self._reuse_summary_fn() if self._reuse_summary_fn is not None else None

    def games_derived(self) -> int:
        """Variant games copied so far, which therefore will not be played (#2523)."""
        return 0 if self._derivation is None else self._derivation.given

    def derived_games_summary(self, pairs: Sequence[PairRecord]) -> dict[str, object] | None:
        """How many of ``pairs`` were copied and what the repeats showed (#2523), ``None`` if
        copying was not asked for."""
        return None if self._derivation is None else self._derivation.summary(pairs)

    def close(self) -> None:
        for pool in self._pool_holder:
            pool.close()


def _warm_shared_card_repository(
    data_folder: Path,
    command: Sequence[str] | None,
    deck: RulesDeckInput,
    deck_path: Path | None = None,
) -> bool:
    """Warm XMage's shared H2 card repository once before parallel paired-comparison workers start."""
    from .play_batch import warm_shared_card_repository

    return warm_shared_card_repository(data_folder, command, deck=deck, deck_path=deck_path)


def parallel_window_player(
    data_folder: str | Path,
    *,
    series_id: str,
    base_deck: RulesDeckInput,
    variant_deck: RulesDeckInput,
    opponents: Sequence[RulesDeckInput],
    paths_by_deck_id: Mapping[str, Path],
    seeds: Sequence[int],
    tested_seats: Sequence[int],
    budget_pairs: int,
    look_every_pairs: int,
    workers: int,
    games_per_jvm: int,
    command: tuple[str, ...] | None = None,
    play_single: PairPlayer | None = None,
    is_cancelled: Callable[[], bool] | None = None,
    on_pair_done: Callable[[int], None] | None = None,
    cancel_error_factory: Callable[[], BaseException] | None = None,
    preloaded: Mapping[tuple[str, int, int], PlayedGame] | None = None,
    on_game_result: Callable[[str, int, int, PlayedGame], None] | None = None,
    on_game_played: Callable[[str, int, int], None] | None = None,
    series_pool: bool | None = None,
    pool: GamePool | None = None,
    table: Mapping[str, object] | None = None,
    table_hash: str | None = None,
    record_pilot_audit: bool = False,
    reuse_baseline: bool = False,
    reuse_spot_check_every: int = 10,
    derive_games: bool | None = None,
    expected_revision_ids: Mapping[str, str | None] | None = None,
    expected_deck_hashes: Mapping[str, str | None] | None = None,
    expected_opponent_revision_ids: Mapping[str, str | None] | None = None,
    expected_opponent_deck_hashes: Mapping[str, str | None] | None = None,
    expected_engine_commit: str | None = None,
    expected_bridge_jar_sha256: str | None = None,
    expected_bridge_qualification_state: str | None = None,
    expected_pilot: str | None = None,
    expected_decision_policy: str | None = None,
) -> WindowPlayer:
    """Execute each O'Brien-Fleming look window in parallel without changing sequential outcomes.

    ``on_game_played`` (arm, seed, seat) is a progress signal only: it fires when the engine has
    played a game to its end, before the chunk returns. Results, their order and the pair
    counting (``on_pair_done``) do not depend on it.

    With ``series_pool`` true (default: the environment switch ``COMMANDER_LAB_STUDIO_SERIES_POOL``)
    or a ``pool``, the games of every window go to worker processes whose bridge JVMs live across
    all windows of the series (#1585): there are no chunks, a free worker takes the next game of
    any table, and the games of a window are the same games with the same seeds, decks and ids as
    on the chunked path. The window is still a barrier: the next one starts when all games of this
    one have a result, so the looks see exactly what they saw before.

    ``derive_games`` (default: on, unless ``COMMANDER_LAB_STUDIO_DERIVE_GAMES`` turns it off)
    lets a pool series copy the variant game from a base game in which no replaced card came up
    (#2523, ``derived_games``). Copies are marked, are never reported to ``on_game_result`` and
    are given out only after the repeats of their window agree.
    """
    from .game_pool import GamePool as _GamePool
    from .game_pool import (
        GamePoolError,
        GameTask,
        jvm_options_of,
        plan_task,
        series_pool_enabled,
        skip_forced_decisions_of,
    )
    from .play_batch import SeriesGame, play_recorded_games
    from .series_record import (
        GAME_KEY_SCHEMA,
        DeterminismViolation,
        ReusableBaselineGame,
        SeriesRecord,
        find_reusable_baseline_games,
        select_spot_check_units,
    )
    from .table_spec import DEFAULT_STYLE, game_wall_limit_seconds

    planned_units = ordered_plan_units(seeds, tested_seats, budget_pairs)
    look_counts = sequential_look_seed_counts(budget_pairs, look_every_pairs)
    windows_by_start: dict[int, list[tuple[int, int]]] = {}
    prev_end = 0
    for end in look_counts:
        window = planned_units[prev_end:end]
        for pos in range(prev_end, end):
            windows_by_start[pos] = window
        prev_end = end
    unit_index = {(seed, seat): idx for idx, (seed, seat) in enumerate(planned_units)}
    contenders = {"base": base_deck, "variant": variant_deck}
    used_workers = max(1, int(workers))
    used_batch = max(1, int(games_per_jvm))
    use_pool = (
        play_single is None
        and not record_pilot_audit
        and (
            pool is not None
            or (series_pool if series_pool is not None else series_pool_enabled(len(opponents) + 1))
        )
    )
    if use_pool and pool is None:
        # Pre-flight (#1661): the pool of this series needs the wall-clock limit of its seat count;
        # a table without one (five and six seats until F6) is refused here, before the manifest or
        # any game is written, not in the middle of planning. No limit is guessed.
        game_wall_limit_seconds(len(opponents) + 1)
    pool_holder: list[GamePool] = [pool] if pool is not None else []
    warmed_holder: list[bool] = []
    games_dir = games_folder(data_folder)
    derivation = (
        _Derivation(swap_rule(base_deck, variant_deck))
        if use_pool and (derive_games if derive_games is not None else derivation_enabled())
        else None
    )

    lock = threading.Lock()
    # Preloaded (resumed) games enter the cache only as planned units whose recorded
    # identity validates (#2226); anything else is replayed, never credited as-is.
    _planned = {(arm, seed, seat) for seed, seat in planned_units for arm in ARMS}
    _deck_ids = {"base": base_deck.deck_id, "variant": variant_deck.deck_id}
    _opponent_ids = [deck.deck_id for deck in opponents]
    cache: dict[tuple[str, int, int], PlayedGame] = {}
    _preloaded_game_ids: dict[str, tuple[str, int, int]] = {}
    for _key, _game in (preloaded or {}).items():
        if _key not in _planned:
            # Extra progress outside the budget-bound plan is rejected,
            # never silently dropped or relabelled (#2226 S1).
            raise ValueError(f"Fortschritt {_key} liegt außerhalb des Plans (nicht fortsetzbar)")
        if not isinstance(_game, Mapping):
            continue
        _arm, _seed, _seat = _key
        _credit, _problem = validate_played_game(
            _game,
            seed=_seed,
            seat=_seat,
            deck_id=_deck_ids[_arm],
            opponent_ids=_opponent_ids,
            expected_revision_id=(expected_revision_ids or {}).get(_arm),
            expected_deck_hash=(expected_deck_hashes or {}).get(_arm),
            expected_opponent_revision_ids=expected_opponent_revision_ids,
            expected_opponent_deck_hashes=expected_opponent_deck_hashes,
            expected_engine_commit=expected_engine_commit,
            expected_bridge_jar_sha256=expected_bridge_jar_sha256,
            expected_bridge_qualification_state=expected_bridge_qualification_state,
            expected_pilot=expected_pilot,
            expected_decision_policy=expected_decision_policy,
            expected_game_id=(
                f"{series_id}-{_arm}-s{_seed}-t{_seat}" if play_single is None else None
            ),
        )
        _exposure = _game.get("exposure")
        if isinstance(_exposure, Mapping) and _exposure.get("game_id"):
            _gid = str(_exposure["game_id"])
            if _gid in _preloaded_game_ids and _preloaded_game_ids[_gid] != _key:
                raise ValueError(f"Doppelte Spiel-ID {_gid} im Fortschritt (nicht fortsetzbar)")
            _preloaded_game_ids[_gid] = _key
        # A recorded failure stays censored (not replayed); an invalid
        # exposure or a malformed failure record replays.
        _failure = _game.get("failure_class")
        if _problem is None or (_exposure is None and isinstance(_failure, str) and bool(_failure)):
            cache[_key] = _game
    seen_games: set[tuple[str, int, int]] = set(cache.keys())
    completed_pairs: set[tuple[int, int]] = {
        (seed, seat)
        for seed, seat in planned_units
        if ("base", seed, seat) in seen_games and ("variant", seed, seat) in seen_games
    }

    resumed_pairs = [unit for unit in planned_units if unit in completed_pairs]

    def _raise_if_cancelled() -> None:
        if is_cancelled is not None and is_cancelled():
            if cancel_error_factory is not None:
                raise cancel_error_factory()
            raise RuntimeError("Serie vom Benutzer abgebrochen")

    def _mark_game_done(arm: str, seed: int, seat: int) -> None:
        new_count: int | None = None
        with lock:
            seen_games.add((arm, seed, seat))
            if (
                ("base", seed, seat) in seen_games
                and ("variant", seed, seat) in seen_games
                and (seed, seat) not in completed_pairs
            ):
                completed_pairs.add((seed, seat))
                new_count = len(completed_pairs)
        if new_count is not None and on_pair_done is not None:
            on_pair_done(new_count)

    planned_tasks: dict[tuple[str, int, int], GameTask] = {}
    record_holder: list[SeriesRecord] = []
    table_snapshot: dict[str, object] | None = (
        copy.deepcopy(dict(table)) if table is not None else None
    )
    normalized_table_hash: str | None = (
        table_hash.strip() or None if isinstance(table_hash, str) else None
    )
    reuse_initialized = False
    spot_check_targets: dict[tuple[int, int], ReusableBaselineGame] = {}
    reuse_reused_games: list[dict[str, object]] = []
    reuse_source_series: set[str] = set()
    reuse_spot_checks_planned = 0
    reuse_spot_checks_verified = 0
    reuse_spot_checks_failed = 0
    reuse_played_base = 0

    def _plan_series_on_pool() -> None:
        """Every game of the series as a complete task, and the manifest (S1, #1660).

        Written once before the first game; a resumed series must plan the same games (same
        decks, JAR, pilot), otherwise the manifest refuses it. The pool series plays the
        default style 0.5 on every seat, as the chunked path does (``TableSpec.ensure_runnable``).
        """
        from .launch import bridge_jar_sha256, engine_command

        used_command = command if command is not None else engine_command(data_folder)
        jar = bridge_jar_sha256(data_folder, used_command)
        if jar is None:
            raise GamePoolError(
                "kein Bridge-JAR im Engine-Befehl: der Pool-Weg plant keine Partie ohne "
                "JAR-SHA und Spielschlüssel (#1660)"
            )
        pin = canonical_xmage_engine_pin()
        skip_forced = skip_forced_decisions_of(used_command)
        jvm_options = jvm_options_of(used_command)
        deck_hashes: dict[str, str] = {}
        for seed, seat in planned_units:
            for arm in ARMS:
                ordered = pod_decks(contenders[arm], opponents, seat + 1)
                planned_tasks[(arm, seed, seat)] = plan_task(
                    task_id=f"{arm}:{seed}:{seat}",
                    seed=seed,
                    game_id=f"{series_id}-{arm}-s{seed}-t{seat}",
                    deck_paths=[str(paths_by_deck_id[deck.deck_id]) for deck in ordered],
                    seat_styles=[DEFAULT_STYLE] * len(ordered),
                    jar_sha256=jar,
                    engine_pin=pin,
                    skip_forced_decisions=skip_forced,
                    jvm_options=jvm_options,
                    table=copy.deepcopy(table_snapshot) if table_snapshot is not None else None,
                    table_hash=normalized_table_hash,
                    deck_hashes=deck_hashes,
                )
        record_holder.append(
            SeriesRecord.open(
                data_folder,
                series_id,
                games=[
                    {"task_id": t.task_id, "game_id": t.game_id, "game_key": t.game_key}
                    for t in planned_tasks.values()
                ],
                table_hash=normalized_table_hash,
                table=copy.deepcopy(table_snapshot) if table_snapshot is not None else None,
            )
        )

    def _init_reuse_from_preloaded() -> None:
        """Seed reuse counters from resumed ``preloaded`` base games so Resume keeps exact n/N."""
        nonlocal reuse_initialized, reuse_played_base, reuse_spot_checks_planned
        nonlocal reuse_spot_checks_verified
        if reuse_initialized:
            return
        reuse_initialized = True
        for (p_arm, p_seed, p_seat), p_game in cache.items():
            if p_arm != "base":
                continue
            src = p_game.get("source")
            if src == "reused":
                src_ser = p_game.get("reused_from_series_id")
                src_gid = p_game.get("reused_from_game_id")
                if isinstance(src_ser, str) and src_ser:
                    reuse_source_series.add(src_ser)
                reuse_reused_games.append(
                    {
                        "seed": p_seed,
                        "seat": p_seat,
                        "game_key": p_game.get("game_key"),
                        "source_series_id": src_ser,
                        "source_game_id": src_gid,
                        "semantic_transcript_sha256": p_game.get("semantic_transcript_sha256"),
                    }
                )
            elif src == "played":
                reuse_played_base += 1
                if p_game.get("spot_check_verified") is True:
                    reuse_spot_checks_planned += 1
                    reuse_spot_checks_verified += 1

    def _prepare_baseline_reuse(window_units: Sequence[tuple[int, int]]) -> None:
        """Look up exact ``studio-game-key-2`` baseline games for ONE look window (#1589)."""
        nonlocal reuse_spot_checks_planned
        if not reuse_baseline or play_single is not None:
            return
        _init_reuse_from_preloaded()
        if not planned_tasks:
            _plan_series_on_pool()
        wanted_keys: dict[tuple[int, int], str] = {}
        for seed, seat in window_units:
            if ("base", seed, seat) not in cache and (seed, seat) not in spot_check_targets:
                gk = planned_tasks[("base", seed, seat)].game_key
                if isinstance(gk, str) and gk:
                    wanted_keys[(seed, seat)] = gk
        if not wanted_keys:
            return
        matched = find_reusable_baseline_games(
            data_folder,
            wanted_keys=wanted_keys,
            exclude_series_id=series_id,
            base_deck_id=base_deck.deck_id,
            exposure_loader=game_exposures,
        )
        spot_units = select_spot_check_units(list(matched.keys()), every=reuse_spot_check_every)
        for unit, candidate in matched.items():
            if unit in spot_units:
                with lock:
                    spot_check_targets[unit] = candidate
                    reuse_spot_checks_planned += 1
                continue
            seed, seat = unit
            played: PlayedGame = {
                "exposure": candidate.exposure,  # type: ignore[typeddict-item]
                "failure_class": None,
                "source": "reused",
                "reused_from_series_id": candidate.source_series_id,
                "reused_from_game_id": candidate.source_game_id,
                "game_key": candidate.game_key,
                "semantic_transcript_sha256": candidate.semantic_transcript_sha256,
            }
            with lock:
                cache[("base", seed, seat)] = played
                reuse_source_series.add(candidate.source_series_id)
                reuse_reused_games.append(
                    {
                        "seed": seed,
                        "seat": seat,
                        "game_key": candidate.game_key,
                        "source_series_id": candidate.source_series_id,
                        "source_game_id": candidate.source_game_id,
                        "semantic_transcript_sha256": candidate.semantic_transcript_sha256,
                    }
                )
            if on_game_result is not None:
                on_game_result("base", seed, seat, played)
            _mark_game_done("base", seed, seat)

    def _verify_live_game(
        arm: str, seed: int, seat: int, summary: Mapping[str, object], played: PlayedGame
    ) -> None:
        """Record live game provenance and verify mandatory spot-check hash (#1589)."""
        nonlocal reuse_spot_checks_verified, reuse_spot_checks_failed, reuse_played_base
        if not reuse_baseline or play_single is not None:
            return
        played["source"] = "played"
        sha = summary.get("semantic_transcript_sha256")
        if isinstance(sha, str) and sha:
            played["semantic_transcript_sha256"] = sha
        task = planned_tasks.get((arm, seed, seat))
        if task is not None and isinstance(task.game_key, str) and task.game_key:
            played["game_key"] = task.game_key
        if arm == "base":
            with lock:
                reuse_played_base += 1
            expected = spot_check_targets.get((seed, seat))
            if expected is not None:
                live_sha = sha if isinstance(sha, str) and sha else ""
                if (
                    summary.get("status") != "finished"
                    or live_sha != expected.semantic_transcript_sha256
                ):
                    with lock:
                        reuse_spot_checks_failed += 1
                    raise DeterminismViolation(
                        expected.game_key,
                        [expected.semantic_transcript_sha256, live_sha or "missing"],
                        [expected.source_game_id, str(summary.get("game_id") or "")],
                    )
                with lock:
                    reuse_spot_checks_verified += 1
                    reuse_source_series.add(expected.source_series_id)
                played["spot_check_verified"] = True

    def _baseline_reuse_summary() -> dict[str, object] | None:
        if not reuse_baseline:
            return None
        _init_reuse_from_preloaded()
        with lock:
            reused_n = len(reuse_reused_games)
            played_n = reuse_played_base
            planned_checks = reuse_spot_checks_planned
            verified_n = reuse_spot_checks_verified
            failed_n = reuse_spot_checks_failed
            sources = sorted(reuse_source_series)
            reused_copy = [dict(item) for item in reuse_reused_games]
        return {
            "enabled": True,
            "game_key_schema": GAME_KEY_SCHEMA,
            "reused_count": reused_n,
            "played_count": played_n,
            "total_base_games": reused_n + played_n,
            "spot_checks_planned": planned_checks,
            "spot_checks_verified": verified_n,
            "spot_checks_failed": failed_n,
            "source_series_ids": sources,
            "reused_games": reused_copy,
        }

    def _run_window_on_pool(missing_units: list[tuple[int, int]]) -> None:
        """Play the missing games of one window on the worker pool (long-lived JVMs)."""
        if not planned_tasks:
            _plan_series_on_pool()
        if not pool_holder:
            pool_holder.append(
                _GamePool(
                    Path(data_folder),
                    workers=used_workers,
                    command=command,
                    private_card_repository=used_workers > 1,
                    game_wall_limit_seconds=game_wall_limit_seconds(len(opponents) + 1),
                )
            )
        units = planned_units[max(unit_index[unit] for unit in missing_units) + 1 :]
        later = units[: _AHEAD * used_workers] if used_workers > 1 else []
        if derivation is None or not derivation.active:
            # With baseline reuse only variant games are sure to be played at all.
            arms = ("variant",) if reuse_baseline else ARMS
            _play_on_pool(
                [(arm, *unit) for unit in missing_units for arm in ARMS],
                ahead=[(arm, *unit) for unit in later for arm in arms],
            )
            return
        _compare_resumed_pairs()
        if not derivation.active:
            _run_window_on_pool(missing_units)
            return
        # The base games come first: they show which variant games are the same game (#2523).
        next_bases = [] if reuse_baseline else [("base", *unit) for unit in later]
        # Base games played ahead are in the journal already. The variant games they do not
        # spare keep the workers busy that would wait for the last base games.
        journaled = record_holder[0].results()
        ready = [
            unit for unit in missing_units if planned_tasks[("base", *unit)].game_id in journaled
        ]
        _play_on_pool([("base", *unit) for unit in ready], ahead=[])
        with lock:
            bases = {unit: cache[("base", *unit)] for unit in ready}
        needed = [
            ("variant", *unit)
            for unit, base_game in bases.items()
            if used_workers > 1 and derivation.transcript(games_dir, base_game, unit[1]) is None
        ]
        _play_on_pool([("base", *unit) for unit in missing_units], ahead=[*needed, *next_bases])
        copies: list[tuple[int, int]] = []
        repeats: dict[tuple[int, int], str] = {}
        to_play: list[tuple[str, int, int]] = []
        for seed, seat in missing_units:
            with lock:
                base_game = cache[("base", seed, seat)]
                if ("variant", seed, seat) in cache:
                    continue
            expected = derivation.transcript(games_dir, base_game, seat)
            if expected is not None and not derivation.wants_repeat():
                derivation.copied += 1
                copies.append((seed, seat))
                continue
            to_play.append(("variant", seed, seat))
            if expected is not None:
                repeats[(seed, seat)] = expected
                derivation.checked += 1
        try:
            _play_on_pool(to_play, ahead=next_bases)
        finally:
            # Also after a cancel: a repeat that was played and differs discards the copies.
            with lock:
                played = [unit for unit in repeats if ("variant", *unit) in cache]
            for seed, seat in played:
                game_id = planned_tasks[("variant", seed, seat)].game_id
                derivation.compare(games_dir, repeats[(seed, seat)], game_id)
            if not derivation.active:
                _drop_copies()
        if not derivation.active:
            _play_on_pool([("variant", *unit) for unit in copies], ahead=[])
            return
        for seed, seat in copies:
            _copy_base_game(seed, seat)

    def _drop_copies() -> None:
        """Remove every copy given out; with one there, the series is counted again (#2523)."""
        with lock:
            stale = [key for key, game in cache.items() if game.get("source") == "derived"]
            for key in stale:
                del cache[key]
        if derivation is None or not stale:
            return
        derivation.given = 0
        raise DerivationRefuted(derivation.refuted_by)

    def _compare_resumed_pairs() -> None:
        """Every resumed pair played in both arms that could have been copied is a repeat too."""
        if derivation is None:
            return
        while resumed_pairs:
            seed, seat = resumed_pairs.pop(0)
            expected = derivation.transcript(games_dir, cache[("base", seed, seat)], seat)
            if expected is not None:
                derivation.checked += 1
                derivation.compare(
                    games_dir, expected, planned_tasks[("variant", seed, seat)].game_id
                )

    def _copy_base_game(seed: int, seat: int) -> None:
        with lock:
            base_exposure = cache[("base", seed, seat)]["exposure"]
        if base_exposure is None:
            raise RuntimeError(f"no base game to copy for seed {seed}, seat {seat}")
        played: PlayedGame = {
            "exposure": derived_exposure(
                base_exposure,
                seat=seat,
                game_id=planned_tasks[("variant", seed, seat)].game_id,
                deck_id=variant_deck.deck_id,
                deck_hash=(expected_deck_hashes or {}).get("variant") or variant_deck.deck_hash,
                revision_id=(expected_revision_ids or {}).get("variant"),
            ),
            "failure_class": None,
            "source": "derived",
        }
        with lock:
            cache[("variant", seed, seat)] = played
        if derivation is not None:
            derivation.given += 1
        _mark_game_done("variant", seed, seat)

    def _play_on_pool(
        games: Sequence[tuple[str, int, int]], *, ahead: Sequence[tuple[str, int, int]]
    ) -> None:
        """Play the uncached ones of ``games``; free workers may start on ``ahead`` (#2492)."""
        with lock:
            wanted = [key for key in games if key not in cache]
            offered = [planned_tasks[key] for key in ahead if key not in cache]
        if not wanted:
            return
        keys = {planned_tasks[key].task_id: key for key in wanted}

        def _on_played(task: GameTask) -> None:
            if on_game_played is not None:
                on_game_played(*keys[task.task_id])

        def _on_done(task: GameTask, summary: Mapping[str, object]) -> None:
            arm, seed, seat = keys[task.task_id]
            played = _summary_to_played_game(summary)
            _verify_live_game(arm, seed, seat, summary, played)
            if on_game_result is not None:
                on_game_result(arm, seed, seat, played)
            with lock:
                cache[(arm, seed, seat)] = played
            _mark_game_done(arm, seed, seat)

        # A window is a barrier, but no worker waits at it: free ones start games of the next.
        pool_holder[0].run(
            [planned_tasks[key] for key in wanted],
            ahead=offered[: _AHEAD * used_workers],
            on_played=_on_played,
            on_done=_on_done,
            should_cancel=is_cancelled,
            record=record_holder[0],
        )
        _raise_if_cancelled()
        with lock:
            lacking = [key for key in wanted if key not in cache]
        if lacking:
            raise RuntimeError(f"the game pool ended without a result for {len(lacking)} games")

    def _run_window(window_units: list[tuple[int, int]]) -> None:
        if play_single is not None:
            with lock:
                tasks = [
                    (arm, seed, seat)
                    for seed, seat in window_units
                    for arm in ARMS
                    if (arm, seed, seat) not in cache
                ]
            if not tasks:
                return

            def _eval_single(item: tuple[str, int, int]) -> tuple[tuple[str, int, int], PlayedGame]:
                w_arm, w_seed, w_seat = item
                _raise_if_cancelled()
                res = play_single(w_arm, w_seed, w_seat)
                if on_game_played is not None and res.get("failure_class") is None:
                    on_game_played(w_arm, w_seed, w_seat)
                if on_game_result is not None:
                    on_game_result(w_arm, w_seed, w_seat, res)
                _mark_game_done(w_arm, w_seed, w_seat)
                return item, res

            if used_workers == 1:
                for item in tasks:
                    key, val = _eval_single(item)
                    with lock:
                        cache[key] = val
            else:
                with ThreadPoolExecutor(
                    max_workers=min(used_workers, len(tasks)),
                    thread_name_prefix=f"paired-{series_id}",
                ) as pool:
                    single_futures = [pool.submit(_eval_single, item) for item in tasks]
                    for single_future in single_futures:
                        key, val = single_future.result()
                        with lock:
                            cache[key] = val
            _raise_if_cancelled()
            return

        _prepare_baseline_reuse(window_units)
        with lock:
            missing_units = [
                (seed, seat)
                for seed, seat in window_units
                if ("base", seed, seat) not in cache or ("variant", seed, seat) not in cache
            ]
        if not missing_units:
            return
        if used_workers > 1 and not use_pool and not pool_holder and not warmed_holder:
            warmed_holder.append(True)
            _warm_shared_card_repository(
                Path(data_folder),
                command,
                base_deck,
                deck_path=paths_by_deck_id.get(base_deck.deck_id),
            )
        if use_pool:
            _run_window_on_pool(missing_units)
            return
        raw_chunks = plan_look_window_chunks(
            missing_units, workers=used_workers, games_per_jvm=used_batch
        )
        with lock:
            chunks = [
                (w_arm, w_seat, [s for s in chunk_seeds if (w_arm, s, w_seat) not in cache])
                for w_arm, w_seat, chunk_seeds in raw_chunks
            ]
        chunks = [c for c in chunks if c[2]]

        def _eval_chunk(
            chunk: tuple[str, int, list[int]],
        ) -> list[tuple[tuple[str, int, int], PlayedGame]]:
            w_arm, w_seat, chunk_seeds = chunk
            _raise_if_cancelled()
            ordered = pod_decks(contenders[w_arm], opponents, w_seat + 1)
            deck_paths = [paths_by_deck_id[deck.deck_id] for deck in ordered]
            series_games = [
                SeriesGame(w_seed, f"{series_id}-{w_arm}-s{w_seed}-t{w_seat}")
                for w_seed in chunk_seeds
            ]
            by_game_id = {g.game_id: g.seed for g in series_games}

            def _on_game(summary: Mapping[str, object]) -> None:
                gid = summary.get("game_id")
                if isinstance(gid, str) and gid in by_game_id:
                    _mark_game_done(w_arm, by_game_id[gid], w_seat)

            def _on_played(gid: str) -> None:
                if on_game_played is not None and gid in by_game_id:
                    on_game_played(w_arm, by_game_id[gid], w_seat)

            summaries = play_recorded_games(
                data_folder,
                deck_paths,
                series_games,
                command=command,
                private_card_repository=(used_workers > 1),
                on_game=_on_game,
                on_played=_on_played,
                record_pilot_audit=record_pilot_audit,
                warm_shared_repository=False,
            )
            results: list[tuple[tuple[str, int, int], PlayedGame]] = []
            for w_seed, summary in zip(chunk_seeds, summaries, strict=True):
                played = _summary_to_played_game(summary)
                if reuse_baseline and record_holder:
                    task = planned_tasks.get((w_arm, w_seed, w_seat))
                    if task is not None:
                        with lock:
                            record_holder[0].record(task.game_id, summary)
                _verify_live_game(w_arm, w_seed, w_seat, summary, played)
                if on_game_result is not None:
                    on_game_result(w_arm, w_seed, w_seat, played)
                _mark_game_done(w_arm, w_seed, w_seat)
                results.append(((w_arm, w_seed, w_seat), played))
            return results

        if used_workers == 1:
            for chunk in chunks:
                for key, val in _eval_chunk(chunk):
                    with lock:
                        cache[key] = val
        else:
            with ThreadPoolExecutor(
                max_workers=min(used_workers, len(chunks)),
                thread_name_prefix=f"paired-{series_id}",
            ) as pool:
                chunk_futures = [pool.submit(_eval_chunk, chunk) for chunk in chunks]
                for chunk_future in chunk_futures:
                    for key, val in chunk_future.result():
                        with lock:
                            cache[key] = val
        _raise_if_cancelled()

    def play(arm: str, seed: int, seat: int) -> PlayedGame:
        _raise_if_cancelled()
        with lock:
            cached = cache.get((arm, seed, seat))
        if cached is not None:
            return cached
        idx = unit_index[(seed, seat)]
        window_units = windows_by_start.get(idx)
        if window_units is None:
            raise RuntimeError(f"unexpected uncached unit at index {idx}: {(arm, seed, seat)}")
        _run_window(window_units)
        with lock:
            return cache[(arm, seed, seat)]

    def _expected_game_key(arm: str, seed: int, seat: int) -> str | None:
        task = planned_tasks.get((arm, seed, seat))
        key = task.game_key if task is not None else None
        return key if isinstance(key, str) and key else None

    return WindowPlayer(
        play,
        pool_holder,
        reuse_summary_fn=_baseline_reuse_summary if reuse_baseline else None,
        expected_game_key_fn=_expected_game_key,
        derivation=derivation,
    )


def format_comparison(result: PairedComparison, *, purpose: object = None) -> str:
    """Compact text view: the question, the answer, the counts and the provenance."""
    question = result["question"]
    lines = [
        f"{result['variant_deck_id']} vs {result['base_deck_id']}  "
        f"[{result['data_class']}]  status {result['status']}",
        f"question: is the difference greater than {question['threshold_pp']} pp?  "
        f"stop reason {result['stop_reason']}",
        f"pairs {result['pairs_completed']}  censored {result['pairs_censored']}  "
        f"unpaired base {result['unpaired_base']} / variant {result['unpaired_variant']}  "
        f"failed games base {result['games_failed_base']} / variant "
        f"{result['games_failed_variant']}  looks {result['looks_used']}/"
        f"{result['looks_planned']}",
    ]
    if result["difference_pp"] is not None:
        ci95 = result["difference_ci95_pp"]
        ci95_text = f"95% CI [{ci95[0]}, {ci95[1]}]" if ci95 is not None else "95% CI -"
        dci = result.get("decision_ci_pp")
        level = result.get("decision_level_pct")
        alpha_used = result.get("decision_alpha")
        decision_ci_text = (
            f"  {level:g}% decision CI (alpha {alpha_used}) [{dci[0]}, {dci[1]}]"
            if dci is not None and level is not None and alpha_used is not None
            else ""
        )
        sign = result.get("seed_sign_test")
        if sign is not None:
            decision_ci_text = (
                f"  seed sign test p {sign['p_value']:.6g} "
                f"({sign['discordant']}/{sign['completed']} discordant seeds)"
            )
        lines.append(
            f"win rate base {_fmt_rate(result['base_rate'])}  variant "
            f"{_fmt_rate(result['variant_rate'])}  difference {result['difference_pp']} pp "
            f"{ci95_text}{decision_ci_text}  (discordant {result['variant_only_wins']} : "
            f"{result['baseline_only_wins']}, descriptive pair sign test p {result['sign_test_p_value']})"
        )
    aid = decision_aid(result, purpose=purpose)
    lines.append(
        f"decision aid: chance variant better {aid['chance_variant_better']}, expected loss if "
        f"adopted {aid['expected_loss_adopt_pp']} pp, if kept {aid['expected_loss_keep_pp']} pp "
        f"(prior sd {aid['prior_sd_pp']} pp)"
        if aid["available"]
        else f"decision aid: unknown ({aid['reason']})"
    )
    lines.append(
        f"seeds {len(result['seeds_completed'])}  pods {len(result['pods'])}  "
        f"tested seats {result['tested_seats']}  engine "
        f"{', '.join(c[:10] for c in result['engine_commits']) or '-'}  pin "
        f"{result['engine_pin'][:10]}  pilots {', '.join(result['pilots']) or '-'}"
    )
    bridge_shas = result.get("bridge_jar_sha256s") or []
    qual_states = result.get("bridge_qualification_states") or []
    sealed = result.get("covered_by_sealed_epoch")
    sealed_label = "yes" if sealed is True else ("no" if sealed is False else "unknown")
    lines.append(
        f"bridge_jar {', '.join(s[:12] for s in bridge_shas) or '-'}  "
        f"qualification {', '.join(qual_states) or '-'}  sealed {sealed_label}"
    )
    acceptance = result.get("identity_acceptance")
    if isinstance(acceptance, Mapping):
        lines.append(
            f"identity acceptance {acceptance.get('status')} "
            f"eligible {acceptance.get('eligible_for_qualified_acceptance')} "
            f"legacy {acceptance.get('legacy')}"
        )
    lines += [f"WARNING {warning}" for warning in result["warnings"]]
    return "\n".join(lines)


def _fmt_rate(rate: float | None) -> str:
    return "-" if rate is None else f"{rate:.3f}"
