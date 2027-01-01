"""Paired overnight comparison series controller and C-3 simulator-readiness audit.

Orchestrates background paired A-vs-B comparison series (same seeds, same seats,
same opponent pod, O'Brien-Fleming sequential looks) on top of ``paired_comparison``
and provides the C-3 simulator readiness audit across a deck and its free Tier-S/A
pool candidates (#1404 Option 6, C-3).

Hard invariants:
- XMage remains the sole rules authority; no rule decisions live here.
- Simulation results stay strictly ``SIMULATED_RESULT`` and never touch ``strength_view``
  weights or the tier list (``simulation`` weight stays 0).
- Fail-closed: missing XMage/pilot catalogs report ``UNKNOWN`` (never fabricated PASS).
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import math
import os
import re
import shutil
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import NamedTuple, TypedDict, cast

from commander_lab.agents.card_knowledge import CardCatalogError, card_facts
from commander_lab.agents.deck_plan import guide_id_for
from commander_lab.bridge_qualification import (
    apply_seat_range_qualification,
    bridge_qualification,
    seat_qualification_fields,
)
from commander_lab.engine.rules.full_game_comparison import (
    PLANNED_PAIR_SD,
    SlotAlignment,
    align_to_baseline_slots,
    cluster_difference_stats,
    difference_quantiles,
    pairs_needed,
)
from commander_lab.engine.rules.project import load_rules_deck_snapshot
from commander_lab.models import RulesDeckInput
from commander_lab.storage.atomic import replace_file_atomic

from . import (
    builder,
    decks,
    launch,
    paired_comparison,
    plan_cost,
    run_modes,
    series_reservation,
    strength_view,
)
from .card_outcomes import pilot_identity, wilson_unrounded
from .decision_aid import decision_aid
from .decks import RevisionCard, lab_snapshot, list_rows, resolve_repo_baseline_cards
from .experiment_plan import seed_plan_with_linked_method
from .games import games_folder
from .launch import (
    MAX_SEATS,
    MIN_SEATS,
    SeriesEngine,
    checked_series_settings,
    engine_state,
    pod_opponent_ids,
    preflight_snapshot_cards,
    resolve_opponent_paths,
    series_engine,
    validate_commander_snapshot_size,
    validate_released_seat_count,
)
from .launch import POD_PRESETS as POD_PRESETS  # re-exported for callers and tests
from .launch import (
    bridge_jar_sha256 as command_bridge_jar_sha256,
)
from .look_design import LEGACY_DESIGN, LookDesign, design_from, exact_design
from .play import (
    header_pilot_fingerprint,
    snapshot_deck_hash,
    snapshot_revision_id,
    studio_policy_version,
)
from .series_record import (
    DETERMINISM_VIOLATION,
    ManifestMismatch,
    series_guard,
    series_key_problem,
    series_violation,
)
from .simulations import (
    build_validity_block,
    canonical_xmage_engine_pin,
    compute_seat_curve,
    wilson_score_interval,
)
from .store import DataClass, StudioStore, now_utc
from .strength import StrengthSettings

SCHEMA_PAIRED_JOB = "studio-paired-series-job-1"

#: The one budget-bound ordered plan-unit builder (#2226 S1), shared by
#: progress/append/preload/live/final/export/resume.
ordered_plan_units = paired_comparison.ordered_plan_units
SCHEMA_READINESS_AUDIT = "studio-sim-readiness-audit-1"

#: Per-worker throughput that #1513 multiplies by the workers: an UNMEASURED assumption, kept as
#: ``assumed_games_per_hour_unmeasured`` and never used for the duration shown. Measured is only
#: the batch series on the Owner PC (#1251): 541.2 games/hour for the WHOLE series with 6 workers
#: and 8 games per JVM, after the #1299 forced-pass option, i.e. about 90 per worker.
ESTIMATED_GAMES_PER_HOUR = 540.0
#: The one measured rate (#1251, whole batch series, 6 workers): the duration shown is the time
#: at this rate, a lower bound while no more than 6 workers run; paired series are unmeasured.
MEASURED_BATCH_GAMES_PER_HOUR = 541.2
MEASURED_BATCH_WORKERS = 6
#: The table size the measured rate belongs to (four seats). For any other table size the
#: duration is UNKNOWN: no throughput is measured for it (n = 0 games), and a rate of another
#: table size is not a floor for it (smaller tables play faster, larger ones are unmeasured).
MEASURED_TABLE_SEATS = 4
THROUGHPUT_SOURCE = (
    "gemessen sind nur 541 Partien/h für eine ganze Batch-Serie mit 6 Workern und 8 Partien je "
    "JVM (#1251), also etwa 90 je Worker; für gepaarte Serien ist der Durchsatz ungemessen"
)
#: Five and six seats (#1661, Owner 2026-11-22): the duration is the measured four-seat rate
#: divided by the measured wall-time ratio of one game at that table against four seats (part
#: B, F6): table A, seeds 1-10, one JVM per game, median wall 12.91 s (4) -> 20.18 s (5) ->
#: 28.73 s (6), n = 10/10 finished games per seat count, SIMULATED_RESULT on the Owner PC
#: (docs/analysis-reports/seats_5_6_part_b_report.md, section 5). A ratio of medians of one
#: table is no floor and no forecast: the figure is a rough orientation from table A, never
#: "mindestens". Two and three seats are not measured.
#: 20.18 / 12.91 = 1.563 -> 1.56; 28.73 / 12.91 = 2.2254 -> 2.23 (the report rounds it to 2.22).
WALL_RATIO_VS_FOUR_SEATS: dict[int, float] = {5: 1.56, 6: 2.23}
WALL_RATIO_GAMES = (10, 10)  # n/N finished games per seat count behind each ratio
WALL_RATIO_SOURCE = (
    "Verhältnis der Wandzeit-Mediane je Partie gegenüber 4 Sitzen aus #1661 Teil B (F6): nur "
    "Tisch A, Seeds 1 bis 10, eine JVM je Partie, Median 12,91 s (4) → 20,18 s (5) → 28,73 s "
    "(6), n = 10/10 Partien je Sitzzahl, Owner-PC (WSL2), SIMULATED_RESULT"
)
#: How much that ratio spreads (part B, section 5): the median of the per-seed ratios on table A
#: and table B's medians against table A at four seats (table B has no four-seat run).
WALL_RATIO_SEED_PAIR_MEDIAN: dict[int, float] = {5: 1.63, 6: 2.63}
WALL_RATIO_TABLE_B_VS_A4: dict[int, float] = {5: 1.43, 6: 1.68}
#: The paired series of part B in the pool (B6/F8, 3 workers, 16 games per JVM): a reference
#: with its own n/N, never the figure used (another path and worker count than the four-seat
#: rate; it would show five seats faster than four).
POOL_REFERENCE_PART_B: dict[int, dict[str, object]] = {
    5: {"games_per_hour": 607.3, "games": 50, "planned": 50, "workers": 3, "games_per_jvm": 16},
    6: {"games_per_hour": 379.2, "games": 72, "planned": 72, "workers": 3, "games_per_jvm": 16},
}
#: Assumed block correlation of the seat rotations of one seed, as in ``power_table`` (#1043).
PLANNING_BLOCK_CORRELATION = 0.25
PLANNING_REFERENCE_EFFECT_PP = 5.0
#: Tables whose plan uses the base win rate 1/N of N equally strong seats (#1661, #1672, #1757):
#: all seat counts except four (2, 3, 5, 6, 7, 8). Four seats keep the engine lane's 0.63 (built
#: on 25 % = 1/4) byte for byte. At two seats p = 1/2 (exact independent pair sd 0.7071, scaled
#: pair_sd 0.7275); at three seats p = 1/3 (exact 0.6667, scaled pair_sd 0.6859).
BASELINE_PLAN_SEATS = (2, 3, 5, 6, 7, 8)
#: Seven and eight seats (#1672): no throughput and no wall-time ratio is measured on the Owner PC,
#: so the duration of a series stays UNKNOWN. What exists is one game per JVM in the cloud container
#: of the feasibility run (research branch ``research/seats-7-8-1672``, report
#: docs/analysis-reports/seats_7_8_feasibility_20261122.md, table A7/A8, seeds 1-6, foreign load,
#: no AppCDS, -Xmx3g, SIMULATED_RESULT, never 4P/6P evidence): per game median wall time
#: (min-max), JVM peak RSS median and maximum, n/N finished games. Shown as a reference beside the
#: plan, never used as a rate. The gate runs of #1672 (report
#: docs/analysis-reports/seats_7_8_simulate_gates_20261122.md on docs/fable-sonnet-haiku-reports,
#: two tables in parallel, foreign load) add a second single-game measurement (median, max, n) and
#: the peak RSS of a JVM with 8 games (two runs, ``batched_rss_mib``); 16 games per JVM, the Studio
#: default, is UNKNOWN (n = 0).
SINGLE_GAME_REFERENCE_7_8: dict[int, dict[str, object]] = {
    7: {
        "wall_seconds_median": 87.0,
        "wall_seconds_range": (46.1, 102.3),
        "rss_mib_median": 955,
        "rss_mib_max": 1343,
        "decisions_median": 9760,
        "games": 6,
        "planned": 6,
        "second_wall_seconds_median": 114.4,
        "second_wall_seconds_max": 140.9,
        "second_games": 8,
        "second_planned": 8,
        "batched_rss_mib": (1231, 883),
    },
    8: {
        "wall_seconds_median": 98.8,
        "wall_seconds_range": (65.7, 121.9),
        "rss_mib_median": 945,
        "rss_mib_max": 1006,
        "decisions_median": 10314,
        "games": 6,
        "planned": 6,
        "second_wall_seconds_median": 143.8,
        "second_wall_seconds_max": 189.0,
        "second_games": 8,
        "second_planned": 8,
        "batched_rss_mib": (1255, 1255),
    },
}
SINGLE_GAME_REFERENCE_7_8_SOURCE = (
    "Machbarkeitsversuch 7/8 Sitze (#1672, docs/analysis-reports/seats_7_8_feasibility_20261122.md "
    "auf dem Forschungs-Branch): Cloud-Container mit Fremdlast, eine JVM je Partie, -Xmx3g, ohne "
    "AppCDS, Tisch A7/A8, Seeds 1 bis 6, SIMULATED_RESULT, kein Owner-PC-Wert"
)
#: The precision a single win share is planned for: +-20 % of the base win rate (relative).
WILSON_RELATIVE_PRECISION = 0.20
_SD_AT_QUARTER = math.sqrt(2 * 0.25 * 0.75)


class MeasuredSpreadSample(NamedTuple):
    """One measured pair-spread sample for pre-run planning (#1590, SIMULATED_RESULT only)."""

    label: str
    source: str
    pairs: int
    planned: int
    clusters: int | None
    sd_pair: float
    deff: float


#: Measured pair-spread samples per table size (#1590): strictly SIMULATED_RESULT, tier-list
#: weight 0, never pooled across table sizes or cohorts. Table sizes 3, 7, 8 have no measured
#: pair spread (n = 0, UNKNOWN).
MEASURED_PAIR_SPREAD_SAMPLES: dict[int, tuple[MeasuredSpreadSample, ...]] = {
    2: (
        MeasuredSpreadSample(
            label="Chulane V38 vs B36",
            source="#1590 E1 (Kommentar 7221392151)",
            pairs=20,
            planned=20,
            clusters=10,
            sd_pair=0.5104,
            deff=1.045,
        ),
    ),
    4: (
        MeasuredSpreadSample(
            label="Precon 3-Karten-Tausch (4 Precons, Sitz 0)",
            source="#1590 Issue-Text",
            pairs=37,
            planned=40,
            clusters=None,
            sd_pair=0.329,
            deff=1.0,
        ),
        MeasuredSpreadSample(
            label="Chulane P27 vs B36",
            source="#1528, PR #1811",
            pairs=80,
            planned=80,
            clusters=20,
            sd_pair=0.4437,
            deff=1.217,
        ),
        MeasuredSpreadSample(
            label="Chulane V38 vs B36",
            source="#1590 E1",
            pairs=20,
            planned=20,
            clusters=5,
            sd_pair=0.6048,
            deff=0.478,
        ),
        MeasuredSpreadSample(
            label="Chulane 1-Karten-Tausch (gleicher Plan)",
            source="#2492 (Kommentar 7991002340)",
            pairs=100,
            planned=100,
            clusters=25,
            sd_pair=0.2245,
            deff=1.025,
        ),
        MeasuredSpreadSample(
            label="Chulane 3-Karten-Tausch (gleicher Plan)",
            source="#2492 (docs/analysis-reports/chulane_series_2492_20261223)",
            pairs=180,
            planned=200,
            clusters=45,
            sd_pair=0.3069,
            deff=0.992,
        ),
        MeasuredSpreadSample(
            label="Chulane 9-Karten-Tausch (gleicher Plan)",
            source="#2492 (Kommentar 7991002340)",
            pairs=100,
            planned=100,
            clusters=25,
            sd_pair=0.4794,
            deff=0.997,
        ),
    ),
    5: (
        MeasuredSpreadSample(
            label="Chulane V38 vs B36",
            source="#1590 E1",
            pairs=25,
            planned=25,
            clusters=5,
            sd_pair=0.2000,
            deff=1.000,
        ),
    ),
    6: (
        MeasuredSpreadSample(
            label="Chulane V38 vs B36",
            source="#1590 E1",
            pairs=30,
            planned=30,
            clusters=5,
            sd_pair=0.3651,
            deff=1.000,
        ),
    ),
}


def _de(value: float, digits: int) -> str:
    """A decimal in German notation (comma), for the duration texts."""
    return f"{value:.{digits}f}".replace(".", ",")


class ObservedTables(NamedTuple):
    """What the played games of a stored series say about its table (#1661)."""

    #: the table sizes of the readable pods, sorted (never dropped because another pod is broken)
    sizes: list[int]
    #: a pod that cannot be read, or counted pairs without a readable pod: the size is not proven
    unreadable: bool


def observed_table_sizes(raw: Mapping[str, object]) -> ObservedTables:
    """The table sizes the played games of a stored series show (#1661).

    Read from the result's ``pods``: each pod is the decks of the other seats of its pairs, as the
    seat rows of the game headers named them (``pair_exposures``), so its size is 1 + that count.
    Fail-closed: a pod that cannot be read (no list of non-empty deck ids, no positive pair count)
    sets ``unreadable`` and keeps the sizes already seen; a result whose readable pods do not
    cover every counted pair (``pairs_completed`` against the sum of the pods' ``pairs``, also
    with no pod at all) is ``unreadable`` too, never "nothing seen".
    """
    result = raw.get("result")
    res: Mapping[str, object] = result if isinstance(result, dict) else {}
    pods = res.get("pods")
    sizes: set[int] = set()
    unreadable = pods is not None and not isinstance(pods, list)
    pod_pairs = 0
    for pod in pods if isinstance(pods, list) else []:
        opponents = pod.get("opponents") if isinstance(pod, dict) else None
        count = pod.get("pairs") if isinstance(pod, dict) else None
        if (
            isinstance(opponents, list)
            and opponents
            and all(isinstance(deck, str) and deck.strip() for deck in opponents)
            and type(count) is int
            and count > 0
        ):
            sizes.add(1 + len(opponents))
            pod_pairs += count
        else:
            unreadable = True  # no deck ids, or no pair count: this pod proves no table
    pairs = res.get("pairs_completed")
    if type(pairs) is int and pairs > 0 and (not sizes or pod_pairs != pairs):
        unreadable = True  # the pods do not cover every counted pair
    return ObservedTables(sorted(sizes), unreadable)


def planning_pair_sd(table_size: int) -> float:
    """The planning sd of one pair at ``table_size`` seats.

    Four seats: the engine lane's conservative 0.63, unchanged. All other seat counts (two, three,
    five to eight): the same conservative factor (0.63 / 0.612) on the exact sd of independent
    games at the base win rate p = 1/N, ``sqrt(2 * p * (1 - p))``: 0.7275 at two, 0.6859 at
    three, 0.582 at five, 0.5422 at six, 0.5091 at seven, 0.4812 at eight seats.
    """
    seats = int(table_size)
    if seats not in BASELINE_PLAN_SEATS:
        return PLANNED_PAIR_SD
    p = 1.0 / seats
    return round(PLANNED_PAIR_SD * math.sqrt(2 * p * (1 - p)) / _SD_AT_QUARTER, 4)


def wilson_games_needed(win_rate: float, relative: float = WILSON_RELATIVE_PRECISION) -> int:
    """Fewest games whose 95 % Wilson interval at the share ``win_rate`` is at most
    ``relative * win_rate`` wide on each side (half the interval width), e.g. +-4 pp at 20 %.

    Uses the Wilson bounds of the card evaluation (``card_outcomes.wilson_unrounded``), unrounded.
    """
    p = float(win_rate)
    if not 0.0 < p < 1.0 or relative <= 0.0:
        raise ValueError("win_rate muss zwischen 0 und 1 liegen, relative größer 0")
    target = relative * p
    games = 1
    while True:
        low, high = wilson_unrounded(p * games, games)
        if (high - low) / 2.0 <= target:
            return games
        games += 1


def planning_baseline(table_size: int) -> dict[str, object]:
    """The base win rate 1/N of a table and the games a single win share needs for +-20 %.

    ``applies_to_plan`` says whether the pair sd of the plan is built on it (two, three, and
    five to eight seats) or the engine lane's 0.63 stays (four seats)."""
    seats = int(table_size)
    if not MIN_SEATS <= seats <= MAX_SEATS:
        raise ValueError(f"Tischgröße muss zwischen {MIN_SEATS} und {MAX_SEATS} liegen")
    p = 1.0 / seats
    games = wilson_games_needed(p)
    return {
        "table_size": seats,
        "win_rate": round(p, 4),
        "win_rate_pct": round(100.0 * p, 1),
        "relative_precision": WILSON_RELATIVE_PRECISION,
        "half_width_pp": round(100.0 * p * WILSON_RELATIVE_PRECISION, 2),
        "games_needed_wilson": games,
        "applies_to_plan": seats in BASELINE_PLAN_SEATS,
        "basis": (
            f"Zufallsbasis 1/{seats} bei {seats} gleich starken Plätzen; ein einzelner "
            f"Siegrate-Anteil braucht {games} Partien, bis das 95-%-Wilson-Intervall höchstens "
            f"±{round(100.0 * p * WILSON_RELATIVE_PRECISION, 2):g} pp (±20 % relativ) breit "
            "ist. Ein Plan, keine Messung."
        ),
    }


SERIES_PURPOSES = ("unspecified", "exploration", "confirmation", "control")
# The id is the prefix of every game id ("<series>-variant-s6105-t3"), and ``games`` refuses
# capitals and more than 80 characters: 60 leave room for seeds of seven digits.
_SAFE_SERIES_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,59}$")


class SeriesCancelledError(RuntimeError):
    """Raised internally when an active paired series is cancelled by the user."""


def look_interim_view(
    snapshot: Mapping[str, object], *, budget_pairs: int, observed_at: str
) -> dict[str, object]:
    """The interim a running series shows from its last planned look (#1828, AK4).

    Read-only digest of a ``paired_comparison.LookSnapshot``: the interval is the look's own, at
    the level spent for that look (``decision_level_pct``), never a 95 % interval that shrinks with
    every pair. A look is not a decision: ``look_decides`` only says whether the stop rule would
    end the series there; the result of the series is the only decision. Figures a look does not
    have (no interval at zero spread, no rate without a pair) stay ``None``, never 0.
    """
    question = snapshot.get("question")
    keys = (
        "look_index",
        "looks_planned",
        "look_alpha",
        "look_decides",
        "censoring_blocker",
        "status",
        "answer",
        "pairs_completed",
        "pairs_attempted",
        "pairs_censored",
        "base_rate",
        "variant_rate",
        "difference_pp",
        "difference_ci95_pp",
        "decision_level_pct",
        "decision_ci_pp",
        "variant_only_wins",
        "baseline_only_wins",
        "tied_pairs",
        "sign_test_p_value",
        "seed_sign_test",
        "derived_games",
    )
    view: dict[str, object] = {key: snapshot.get(key) for key in keys}
    derived = snapshot.get("derived_games")
    view["derived_games_note"] = paired_comparison.derived_games_note(
        derived if isinstance(derived, Mapping) else None
    )
    view["data_class"] = DataClass.SIMULATED_RESULT.value
    view["partial"] = True
    view["pairs_budget"] = budget_pairs
    view["threshold_pp"] = question.get("threshold_pp") if isinstance(question, Mapping) else None
    view["observed_at"] = observed_at
    return view


def _copy_mark(pair: Mapping[str, object]) -> dict[str, object]:
    """``variant_source`` of a pair whose variant game was copied, not played (#2523)."""
    return {"variant_source": pair["variant_source"]} if pair.get("variant_source") else {}


def validate_series_id(series_id: str) -> str:
    cleaned = series_id.strip()
    if not _SAFE_SERIES_ID.fullmatch(cleaned):
        raise ValueError(
            "invalid series_id: 1 to 60 lower-case letters, digits, '-' and '_', "
            "starting with a letter or digit"
        )
    return cleaned


def _planned_detectable(pairs: int, seats_per_seed: int, sd: float = PLANNED_PAIR_SD) -> float:
    """``(t95 + t80) * sd / sqrt(pairs)`` with t at (seeds - 1) df, as the evaluation uses."""
    seeds = max(1, math.ceil(pairs / seats_per_seed))
    t95, t80 = difference_quantiles(max(1, seeds - 1))
    return (t95 + t80) * sd / math.sqrt(pairs)


def current_look_design(
    budget_pairs: int, *, seats_per_seed: int, table_size: int, purpose: str
) -> LookDesign:
    """The stop design of a series planned now (#2490): exact look levels, and a futility rule
    that protects the difference the budget was planned to detect. A control plays its whole
    budget: its gate reads the interval, so an early stop would weaken the control."""
    detectable = _planned_detectable(budget_pairs, seats_per_seed, planning_pair_sd(table_size))
    design = exact_design(100.0 * detectable)
    return replace(design, futility_effect_pp=None) if purpose == "control" else design


def _measured_spread_band(pairs: int, seats: int, table_size: int) -> dict[str, object]:
    """Empirical pair-spread planning band for ``table_size`` seats (#1590).

    Never pools across table sizes or cohorts and never replaces the conservative planning sd
    (0.63 / ``planning_pair_sd``). All samples stay ``SIMULATED_RESULT`` with tier-list weight 0;
    table sizes without measurements report ``UNKNOWN`` (``available=False``).
    """
    size = int(table_size)
    samples = MEASURED_PAIR_SPREAD_SAMPLES.get(size, ())
    if not samples:
        return {
            "available": False,
            "table_size": size,
            "data_class": DataClass.UNKNOWN.value,
            "reason": "keine gemessene Paar-Streuung für diese Tischgröße (n = 0 Paare, UNKNOWN)",
        }
    seeds = max(1, math.ceil(pairs / seats))
    effect = PLANNING_REFERENCE_EFFECT_PP / 100.0
    sample_rows: list[dict[str, object]] = []
    detectables: list[float] = []
    needed_counts: list[int] = []
    for sample in samples:
        detectable_pp: float | None = (
            None
            if seeds < 2
            else round(
                _planned_detectable(pairs, seats, sample.sd_pair) * math.sqrt(sample.deff) * 100.0,
                1,
            )
        )
        needed_base = pairs_needed(effect, sample.sd_pair)
        while _planned_detectable(needed_base, seats, sample.sd_pair) > effect:
            needed_base += 1
        sample_pairs_needed = math.ceil(needed_base * sample.deff)
        if detectable_pp is not None:
            detectables.append(detectable_pp)
        needed_counts.append(sample_pairs_needed)
        sample_rows.append(
            {
                "label": sample.label,
                "source": sample.source,
                "pairs": sample.pairs,
                "planned": sample.planned,
                "n_of_N": f"{sample.pairs}/{sample.planned}",
                "clusters": sample.clusters,
                "sd_pair": sample.sd_pair,
                "deff": sample.deff,
                "detectable_pp": detectable_pp,
                "pairs_needed": sample_pairs_needed,
                "data_class": DataClass.SIMULATED_RESULT.value,
            }
        )
    return {
        "available": True,
        "table_size": size,
        "sd_pair_min": min(s.sd_pair for s in samples),
        "sd_pair_max": max(s.sd_pair for s in samples),
        "detectable_pp_min": min(detectables) if detectables else None,
        "detectable_pp_max": max(detectables) if detectables else None,
        "pairs_needed_min": min(needed_counts),
        "pairs_needed_max": max(needed_counts),
        "data_class": DataClass.SIMULATED_RESULT.value,
        "tier_list_weight": 0,
        "is_planning_band_only": True,
        "samples": sample_rows,
        "caveat": (
            "Nur Planungs-Bandbreite aus bisher gemessenen SIMULATED_RESULT-Serien dieser "
            "Tischgröße (Tierlisten-Gewicht 0, keine Kohortenmischung); kein Garantiewert und "
            "ersetzt nicht den konservativen Planungswert."
        ),
    }


def planned_detectable_difference_pp(
    budget_pairs: int, seats_per_seed: int, table_size: int = MEASURED_TABLE_SEATS
) -> dict[str, object]:
    """What ``budget_pairs`` can detect before a game is played, with the assumptions named.

    The arithmetic of the evaluation (``cluster_difference_stats``: Student-t quantiles at
    seeds - 1 degrees of freedom, one cluster per seed) on the assumed pair sd 0.63, the
    engine lane's conservative planning value (exact for independent games at a 25 % win rate:
    ``sqrt(2 * 0.25 * 0.75) = 0.612``). The pairing correlation is unmeasured, so the sd is not
    lowered for it; the seat rotations of one seed count with the design effect
    ``1 + (m - 1) * 0.25`` at the upper end. A plan, not a measurement.

    ``table_size`` (seats at the table, never the seats per seed: without rotation that is 1)
    names the base win rate 1/N (``baseline``); at two, three, and five to eight seats the pair
    sd is built on it (``planning_pair_sd``), at four seats the 0.63 stays.
    """
    pairs = max(2, int(budget_pairs))
    seats = max(1, int(seats_per_seed))
    baseline = planning_baseline(table_size)
    sd = planning_pair_sd(table_size)
    on_baseline = bool(baseline["applies_to_plan"])
    p = 1.0 / int(table_size) if on_baseline else 0.25
    design_effect = 1.0 + (seats - 1) * PLANNING_BLOCK_CORRELATION
    seeds = max(1, math.ceil(pairs / seats))
    # one seed: no spread between seeds, the evaluation gives no interval either (unknown)
    low: float | None = _planned_detectable(pairs, seats, sd) if seeds >= 2 else None
    effect = PLANNING_REFERENCE_EFFECT_PP / 100.0
    needed = pairs_needed(effect, sd)  # normal quantiles: a lower bound
    while _planned_detectable(needed, seats, sd) > effect:
        needed += 1
    return {
        "budget_pairs": pairs,
        "detectable_pp_low": None if low is None else round(low * 100.0, 1),
        "detectable_pp_high": (
            None if low is None else round(low * math.sqrt(design_effect) * 100.0, 1)
        ),
        "reference_effect_pp": PLANNING_REFERENCE_EFFECT_PP,
        "pairs_needed_low": needed,
        "pairs_needed_high": math.ceil(needed * design_effect),
        "assumptions": {
            "confidence": 0.95,
            "power": 0.80,
            "quantiles": "Student-t at seeds - 1 degrees of freedom (as cluster_difference_stats)",
            "degrees_of_freedom": max(1, seeds - 1),
            "pair_sd": sd,
            "pair_sd_independent_exact": round(math.sqrt(2 * p * (1 - p)), 4),
            "pair_sd_win_rate_pct": round(100.0 * p, 1),
            "pair_sd_basis": (
                (
                    f"conservative planning value on the base win rate 1/{int(table_size)}: "
                    f"independent games at {round(100.0 * p, 1):g} % win rate give "
                    f"{round(math.sqrt(2 * p * (1 - p)), 3):g}, times 0.63 / 0.612 as at four "
                    "seats; pairing correlation unmeasured"
                )
                if on_baseline
                else (
                    "conservative planning value; independent games at 25 % win rate give "
                    "0.612; pairing correlation unmeasured"
                )
            ),
            "seats_per_seed": seats,
            "design_effect": round(design_effect, 4),
            "block_correlation_assumed": PLANNING_BLOCK_CORRELATION,
            "sequential_looks": "not included (O'Brien-Fleming looks cost a little power)",
        },
        "baseline": baseline,
        "measured_spread_band": _measured_spread_band(pairs, seats, int(table_size)),
    }


def rotation_plan(
    table_size: int, budget_pairs: int, *, rotate_seats: bool = True, first_seed: int = 0
) -> dict[str, object]:
    """The seat rotation of a paired series before a game is played (#1702).

    One unit is one pair at one tested seat of one seed, seed by seed and seat by seat, cut at
    the budget, exactly as ``run_comparison_series`` plays them. The engine starts the game at
    seat ``seed % table_size`` (consecutive seeds), so a **block** of ``table_size`` consecutive
    seeds at ``table_size`` tested seats (``table_size ** 2`` pairs) plays every combination of
    starting seat and tested seat exactly once: 25 pairs at five seats, 36 at six, which is 25
    or 36 games per arm. A budget that is not a whole number of blocks leaves the rotation
    incomplete; this says so (``rotation_complete`` false, the cells that are missing) and
    never rounds the budget on its own.
    """
    seats = int(table_size)
    if not MIN_SEATS <= seats <= MAX_SEATS:
        raise ValueError(f"Tischgröße muss zwischen {MIN_SEATS} und {MAX_SEATS} liegen")
    pairs = int(budget_pairs)
    if pairs < 1:
        raise ValueError("budget_pairs muss mindestens 1 sein")
    tested = list(range(seats)) if rotate_seats else [0]
    seeds_planned = -(-pairs // len(tested))
    units = ordered_plan_units([first_seed + i for i in range(seeds_planned)], tested, pairs)
    cells: dict[tuple[int, int], int] = {
        (start, seat): 0 for start in range(seats) for seat in tested
    }
    for seed, seat in units:
        cells[(seed % seats, seat)] += 1
    block_pairs = seats * len(tested)
    full_blocks, remainder = divmod(pairs, block_pairs)
    counts = sorted(cells.values())
    return {
        "table_size": seats,
        "rotate_seats": bool(rotate_seats),
        "tested_seats": tested,
        "budget_pairs": pairs,
        "plan_units": [[seed, seat] for seed, seat in units],
        "seeds_planned": seeds_planned,
        "seed_rule": "consecutive",
        "starting_seat_rule": "seed % table_size",
        "pairs_per_block": block_pairs,
        "games_per_arm_per_block": block_pairs,
        "full_blocks": full_blocks,
        "remainder_pairs": remainder,
        "seat_mode": "seat_rotation" if rotate_seats else "fixed_test_seat",
        "block_complete": remainder == 0,
        "rotation_complete": bool(rotate_seats) and remainder == 0,
        "cells_total": len(cells),
        "cells_missing": sum(1 for count in cells.values() if count == 0),
        "cells_min_pairs": counts[0],
        "cells_max_pairs": counts[-1],
        "max_games": 2 * pairs,
        "games_per_arm": pairs,
    }


LOCAL_THROUGHPUT_MIN_GAMES = 10


def _valid_elapsed_seconds(value: object) -> float | None:
    if (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0.0
    ):
        return float(value)
    return None


def _resume_elapsed_seconds(raw: Mapping[str, object]) -> float | None:
    elapsed = _valid_elapsed_seconds(raw.get("active_run_seconds"))
    played = raw.get("games_played")
    if elapsed == 0.0 and type(played) is int and played > 0:
        return None
    return elapsed


def _nonempty_str_set(value: object) -> frozenset[str] | None:
    if not isinstance(value, list) or not value:
        return None
    cleaned: set[str] = set()
    for item in value:
        if not isinstance(item, str) or not item.strip():
            return None
        cleaned.add(item.strip())
    return frozenset(cleaned)


def _series_table_size(raw: Mapping[str, object]) -> int | None:
    table_seats: int | None = None
    if "table" in raw and raw["table"] is not None:
        table = raw["table"]
        if not isinstance(table, Mapping):
            return None
        seats = table.get("seats")
        if type(seats) is not int or seats < MIN_SEATS:
            return None
        table_seats = seats
    opp_seats: int | None = None
    opp_deck_ids = raw.get("opponent_deck_ids")
    if opp_deck_ids is not None:
        if not isinstance(opp_deck_ids, list) or not opp_deck_ids:
            return None
        opp_seats = 1 + len(opp_deck_ids)
    if table_seats is not None and opp_seats is not None and table_seats != opp_seats:
        return None
    return table_seats if table_seats is not None else opp_seats


def _zero_int_count(container: object, key: str) -> bool:
    if container is None:
        return True
    if not isinstance(container, Mapping):
        return False
    count = container.get(key)
    return type(count) is int and count == 0


def _execution_int(raw: Mapping[str, object], result: Mapping[str, object], key: str) -> int | None:
    values: set[int] = set()
    for src in (raw.get("execution"), result.get("execution")):
        if src is None:
            continue
        if not isinstance(src, Mapping):
            return None
        if key not in src or src[key] is None:
            continue
        value = src[key]
        if type(value) is not int or value < 1:
            return None
        values.add(value)
    return next(iter(values)) if len(values) == 1 else None


def measure_local_paired_throughput(
    data_folder: str | Path,
    *,
    table_size: int,
    engine_pin: str | None = None,
    bridge_jar_sha256: str | None = None,
    min_games: int = LOCAL_THROUGHPUT_MIN_GAMES,
) -> plan_cost.MeasuredThroughput | None:
    """Measure paired-series throughput from completed local series in one strict cohort.

    Fail-closed: only completed series with a single matching engine commit, a single bridge JAR
    SHA-256, valid non-empty pilot/policy identifiers, explicit ``workers`` and ``games_per_jvm``,
    consistent matching table size, zero reused baseline games, zero derived games, finite
    positive ``active_run_seconds`` and positive ``games_played`` count are admitted. Series from
    different cohorts are never added together; if multiple cohorts exist, only the most recently
    ended cohort with at least ``min_games`` (default 10) is used.
    """
    folder = games_folder(data_folder)
    if not folder.is_dir():
        return None
    target_pin = (engine_pin or canonical_xmage_engine_pin()).strip()
    if not target_pin:
        return None
    target_jar = bridge_jar_sha256.strip() if isinstance(bridge_jar_sha256, str) else None
    target_size = int(table_size)
    # cohort_key -> [total_games, total_seconds, series_count, latest_ended_at]
    cohorts: dict[
        tuple[str, int, int, tuple[str, ...], tuple[str, ...]],
        tuple[int, float, int, str],
    ] = {}
    for path in sorted(folder.glob("paired-*.paired.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(raw, Mapping) or raw.get("status") != "completed":
            continue
        result = raw.get("result")
        if not isinstance(result, Mapping):
            continue
        commits = _nonempty_str_set(result.get("engine_commits"))
        if commits != frozenset({target_pin}):
            continue
        jars = _nonempty_str_set(result.get("bridge_jar_sha256s"))
        if jars is None or len(jars) != 1:
            continue
        jar_sha = next(iter(jars))
        if target_jar and jar_sha != target_jar:
            continue
        pilots = _nonempty_str_set(result.get("pilots"))
        policies = _nonempty_str_set(result.get("decision_policies"))
        if pilots is None or policies is None:
            continue
        workers = _execution_int(raw, result, "workers")
        games_per_jvm = _execution_int(raw, result, "games_per_jvm")
        if workers is None or games_per_jvm is None:
            continue
        if _series_table_size(raw) != target_size:
            continue
        if not _zero_int_count(result.get("baseline_reuse"), "reused_count"):
            continue
        if not _zero_int_count(result.get("derived_games"), "derived_count"):
            continue
        elapsed = _valid_elapsed_seconds(raw.get("active_run_seconds"))
        played = raw.get("games_played")
        if elapsed is None or elapsed <= 0.0 or type(played) is not int or played <= 0:
            continue
        ended_at = raw.get("ended_at")
        ended_key = ended_at.strip() if isinstance(ended_at, str) else ""
        cohort_key = (
            jar_sha,
            workers,
            games_per_jvm,
            tuple(sorted(pilots)),
            tuple(sorted(policies)),
        )
        prev_games, prev_seconds, prev_count, prev_ended = cohorts.get(cohort_key, (0, 0.0, 0, ""))
        cohorts[cohort_key] = (
            prev_games + played,
            prev_seconds + elapsed,
            prev_count + 1,
            max(prev_ended, ended_key),
        )
    eligible = [
        (key, stats)
        for key, stats in cohorts.items()
        if stats[0] >= int(min_games) and stats[1] > 0.0
    ]
    if not eligible:
        return None
    (
        (jar_sha, workers, games_per_jvm, _pilots, _policies),
        (
            total_games,
            total_seconds,
            series_count,
            _latest_ended,
        ),
    ) = max(eligible, key=lambda item: (item[1][3], item[0]))
    rate = round(total_games * 3600.0 / total_seconds, 1)
    if not math.isfinite(rate) or rate <= 0.0:
        return None
    return plan_cost.MeasuredThroughput(
        games_per_hour=rate,
        source=(
            f"lokaler Store, {target_size} Sitze, {workers} Worker, "
            f"{games_per_jvm} Partien/JVM, Pin {target_pin[:8]}, Bridge {jar_sha[:8]}, "
            f"n={total_games} Partien aus {series_count} "
            f"{'Serie' if series_count == 1 else 'Serien'}"
        ),
    )


def planned_with_cost_table(
    budget_pairs: int,
    seats_per_seed: int,
    table_size: int = MEASURED_TABLE_SEATS,
    *,
    target_pp: float = PLANNING_REFERENCE_EFFECT_PP,
    measured_throughput: plan_cost.MeasuredThroughput | None = None,
) -> dict[str, object]:
    """The plan of ``planned_detectable_difference_pp`` plus ``cost_table`` (#1920, B2).

    The cost table (``plan_cost.plan_cost_table``) is planning arithmetic on the same pair sd,
    Student-t quantiles and design effect; it carries the throughput basis and the display-only
    ``below_detection_limit`` flag for ``target_pp``. Nothing here starts or blocks a series.
    """
    plan = planned_detectable_difference_pp(budget_pairs, seats_per_seed, table_size)
    seats = max(1, int(seats_per_seed))
    sd = planning_pair_sd(table_size)
    cost = plan_cost.plan_cost_table(
        budget_pairs=cast(int, plan["budget_pairs"]),
        target_pp=target_pp,
        seats_per_seed=seats,
        sd=sd,
        design_effect=1.0 + (seats - 1) * PLANNING_BLOCK_CORRELATION,
        detectable=lambda pairs: _planned_detectable(pairs, seats, sd),
        measured_throughput=measured_throughput,
    )
    return {**plan, "cost_table": cost}


def table_plan(
    table_size: int,
    budget_pairs: int,
    *,
    rotate_seats: bool = True,
    target_pp: float = PLANNING_REFERENCE_EFFECT_PP,
    data_folder: str | Path | None = None,
    measured_throughput: plan_cost.MeasuredThroughput | None = None,
) -> dict[str, object]:
    """The plan of a series at ``table_size`` seats, also behind the seat lock (#1702).

    The usual plan (detectable difference at the seats per seed, base win rate 1/N) plus
    ``table``: the rotation (``rotation_plan``), the effort (games, duration: measured at four
    seats, a rough orientation from table A at five and six, UNKNOWN at two and three) and
    whether the Studio may start this table at all. Planning a locked table starts nothing;
    ``released`` false and ``locked_text`` say why.
    """
    rotation = rotation_plan(table_size, budget_pairs, rotate_seats=rotate_seats)
    seats_per_seed = len(cast(list[int], rotation["tested_seats"]))
    resolved_throughput = measured_throughput
    if resolved_throughput is None and data_folder is not None:
        resolved_throughput = measure_local_paired_throughput(data_folder, table_size=table_size)
    plan = planned_with_cost_table(
        budget_pairs,
        seats_per_seed,
        table_size,
        target_pp=target_pp,
        measured_throughput=resolved_throughput,
    )
    effort = estimate_series_duration(
        budget_pairs, seats_per_seed=seats_per_seed, table_size=table_size
    )
    effort.pop("planning", None)
    released = table_size <= launch.MAX_RELEASED_SEATS  # read at call time: one lock line
    locked_text = (
        None
        if released
        else (
            f"Tische mit {table_size} Sitzen sind nicht freigegeben: Das Studio startet "
            f"{MIN_SEATS} bis {launch.MAX_RELEASED_SEATS} Sitze. Die Planung zeigt, was eine Serie "
            "wäre; gestartet wird sie erst nach Qualifikation und Owner-Freigabe (E15 Q5)."
        )
    )
    return {
        **plan,
        "table": {
            **rotation,
            "released": released,
            "max_released_seats": launch.MAX_RELEASED_SEATS,
            "locked_text": locked_text,
            "effort": effort,
        },
    }


def single_game_reference_text(size: int) -> str:
    """The warning of a table of seven or eight seats (#1672): duration and memory of one game in
    the container of the feasibility run, with n/N and origin; no Owner-PC value, no rate."""
    ref = SINGLE_GAME_REFERENCE_7_8[int(size)]
    low, high = cast(tuple[float, float], ref["wall_seconds_range"])
    second_median = float(cast(float, ref["second_wall_seconds_median"]))
    second_max = float(cast(float, ref["second_wall_seconds_max"]))
    batch_a, batch_b = cast(tuple[int, int], ref["batched_rss_mib"])
    return (
        f"Hinweis {size} Sitze: eine Partie dauerte im Median {_de(float(cast(float, ref['wall_seconds_median'])), 1)} s "
        f"({_de(low, 1)} bis {_de(high, 1)} s) bei etwa {ref['decisions_median']} Entscheidungen, "
        f"Spitzen-Speicher der Engine (RSS) im Median {ref['rss_mib_median']} MiB, höchstens "
        f"{ref['rss_mib_max']} MiB (n = {ref['games']}/{ref['planned']} Partien; "
        f"{SINGLE_GAME_REFERENCE_7_8_SOURCE}). Zweite Messung (Gates #1672, zwei Tische parallel, "
        f"Fremdlast): Median {_de(second_median, 1)} s, bis {_de(second_max, 1)} s "
        f"(n = {ref['second_games']}/{ref['second_planned']} Partien); Spitzen-Speicher einer JVM mit "
        f"8 Partien {batch_a} und {batch_b} MiB (2 Läufe). Bei 16 Partien je JVM (Studio-Standard) "
        "ist der Speicher unbekannt (n = 0): wenige Worker wählen und den freien Arbeitsspeicher "
        "prüfen (je Worker eine JVM mit bis zu 3 GB Heap)."
    )


def estimate_series_duration(
    budget_pairs: int,
    *,
    pairs_planned_max: int | None = None,
    workers: int | None = None,
    games_per_jvm: int | None = None,
    seats_per_seed: int = 4,
    table_size: int = MEASURED_TABLE_SEATS,
) -> dict[str, object]:
    """Pre-run duration floor and plan for a paired A-vs-B comparison series.

    The measured rate belongs to a table of ``MEASURED_TABLE_SEATS`` seats: there the duration
    is the time at that rate (``MEASURED_BATCH_GAMES_PER_HOUR``, a whole 6-worker batch series),
    a lower bound, not a forecast, while no more than 6 workers run. At five and six seats it is
    a rough orientation from table A (``duration_kind`` ``rough_orientation``, neither floor nor
    forecast): the four-seat batch rate divided by the ratio of the wall-time medians of table A
    (``WALL_RATIO_VS_FOUR_SEATS``, with its n/N and its spread), never called a floor (``minimum_*`` stay None, ``estimated_*`` carry it); the part-B pool rate is
    shown beside it as a reference with its own n/N. At two and three seats nothing is measured:
    UNKNOWN (``duration_known`` false, no seconds, no minutes). ``estimated_seconds`` /
    ``estimated_minutes`` keep their names for older readers. The #1513 per-worker figure stays
    visible as an unmeasured assumption.
    """
    size = int(table_size)
    if not MIN_SEATS <= size <= MAX_SEATS:
        # never a silent stand-in table: the plan block would name another size
        raise ValueError(f"Tischgröße muss zwischen {MIN_SEATS} und {MAX_SEATS} liegen")
    used_workers = max(1, int(workers)) if workers is not None else 1
    assumed_rate = ESTIMATED_GAMES_PER_HOUR * used_workers
    pairs = max(0, int(pairs_planned_max if pairs_planned_max is not None else budget_pairs))
    max_games = pairs * 2
    ratio = WALL_RATIO_VS_FOUR_SEATS.get(size)
    floor = size == MEASURED_TABLE_SEATS
    known = floor or ratio is not None
    rate = MEASURED_BATCH_GAMES_PER_HOUR / (ratio if ratio is not None else 1.0)
    seconds = round(max_games * (3600.0 / rate))
    minutes = round(seconds / 60.0, 1)
    floor_holds = used_workers <= MEASURED_BATCH_WORKERS
    pool_ref = POOL_REFERENCE_PART_B.get(size)
    if floor:
        basis = (
            f"mindestens ~{minutes} min bei der gemessenen Rate von "
            f"{MEASURED_BATCH_GAMES_PER_HOUR:.0f} Partien/h; {THROUGHPUT_SOURCE}, die Dauer "
            "ist vermutlich deutlich länger"
            + ("" if floor_holds else " (mit mehr als 6 Workern keine sichere Untergrenze)")
            + ". 2 Partien je Paar; früher Stopp je nach Look möglich."
        )
    elif ratio is not None and pool_ref is not None:
        pool_rate = float(cast(float, pool_ref["games_per_hour"]))
        basis = (
            f"grobe Orientierung ~{_de(minutes, 1)} min aus Tisch A (weder Untergrenze noch "
            f"Prognose): die Batch-Rate des Vierertischs {MEASURED_BATCH_GAMES_PER_HOUR:.0f} "
            "Partien/h (ganze Batch-Serie, 6 Worker, 8 Partien je JVM, #1251) geteilt durch "
            f"{_de(ratio, 2)} = {rate:.0f} Partien/h; {WALL_RATIO_SOURCE}. Das Verhältnis streut: "
            f"Median der Seed-Paar-Verhältnisse {_de(WALL_RATIO_SEED_PAIR_MEDIAN[size], 2)}, "
            f"Tisch B gegen Tisch A mit 4 Sitzen etwa {_de(WALL_RATIO_TABLE_B_VS_A4[size], 2)}. "
            f"Gemessen ist bei {size} Sitzen die gepaarte Serie im Pool mit "
            f"{pool_ref['workers']} Workern mit {pool_rate:.0f} Partien/h "
            f"(n = {pool_ref['games']}/{pool_ref['planned']} Partien, #1661 Teil B, B6), "
            f"{'schneller' if pool_rate > rate else 'langsamer'} als dieser Wert: die Dauer "
            "kann deutlich kürzer oder länger sein. Bis zu "
            f"{max_games} Partien ({pairs} je Arm), 2 Partien je Paar; früher Stopp je nach "
            "Look möglich."
        )
    else:
        basis = (
            f"unbekannt (UNKNOWN): für einen Tisch mit {size} Sitzen ist kein "
            "Durchsatz gemessen (n = 0 Partien). Gemessen ist nur der Vierertisch "
            f"({MEASURED_BATCH_GAMES_PER_HOUR:.0f} Partien/h, ganze Batch-Serie, 6 Worker, "
            "8 Partien je JVM, #1251, Zahl der Partien im Repository nicht belegt) und das "
            "Wandzeit-Verhältnis für 5 und 6 Sitze (#1661 Teil B); ein Wert eines anderen "
            "Tisches ist hier weder Schätzung noch Untergrenze. "
            f"Der Aufwand ist die Zahl der Partien: bis zu {max_games} "
            f"({pairs} je Arm), 2 Partien je Paar."
        )
    reference = SINGLE_GAME_REFERENCE_7_8.get(size)
    if reference is not None:
        basis += " " + single_game_reference_text(size)
    payload: dict[str, object] = {
        "budget_pairs": int(budget_pairs),
        "table_size": size,
        "duration_known": known,
        "duration_kind": "floor" if floor else ("rough_orientation" if known else "unknown"),
        "measured_table_seats": MEASURED_TABLE_SEATS,
        "measured_games": None,  # the number of games behind the 541.2 is not in the repository
        "max_games": max_games,
        "measured_batch_games_per_hour": MEASURED_BATCH_GAMES_PER_HOUR,
        "games_per_hour_used": round(rate, 1) if known else None,
        "wall_ratio_vs_four_seats": ratio,
        "wall_ratio_games": list(WALL_RATIO_GAMES) if ratio is not None else None,
        "wall_ratio_seed_pair_median": WALL_RATIO_SEED_PAIR_MEDIAN.get(size),
        "wall_ratio_table_b_vs_a4": WALL_RATIO_TABLE_B_VS_A4.get(size),
        "pool_reference_part_b": dict(pool_ref) if pool_ref is not None else None,
        "single_game_reference": (
            {
                **{k: list(v) if isinstance(v, tuple) else v for k, v in reference.items()},
                "source": SINGLE_GAME_REFERENCE_7_8_SOURCE,
                "multi_game_jvm_memory_known": False,  # at 16 games per JVM (n = 0)
            }
            if reference is not None
            else None
        ),
        "minimum_seconds": seconds if floor else None,
        "minimum_minutes": minutes if floor else None,
        "minimum_is_lower_bound": floor_holds and floor,
        "estimated_seconds": seconds if known else None,
        "estimated_minutes": minutes if known else None,
        "assumed_games_per_hour_unmeasured": int(assumed_rate),
        "workers": used_workers,
        "throughput_measured_for_paired_series": False,
        "throughput_source": THROUGHPUT_SOURCE,
        "basis": basis,
        "planning": planned_detectable_difference_pp(max(2, pairs), seats_per_seed, size),
    }
    if games_per_jvm is not None:
        payload["games_per_jvm"] = int(games_per_jvm)
    return payload


def is_revision_ref(ref: str) -> bool:
    """A Studio deck state (``<deck>@<hash>`` or ``repo:<stem>``), not a repository precon."""
    return "@" in ref or ref.startswith("repo:")


def _expected_revision_id(ref: object) -> str | None:
    """The revision a job ref binds (#2226): the ref itself when it is a revision
    ref (the snapshot written from it names it as ``studio_revision_id``, which
    the exposure seat records as ``revision_id``), else ``None`` (unknown)."""
    if isinstance(ref, str) and is_revision_ref(ref.strip()):
        return ref.strip()
    return None


def _expected_deck_hash(deck: object, path: Path | None) -> str | None:
    """The deck hash a game header names for this arm (#2226): the snapshot
    file's hash (``play.snapshot_deck_hash``, the same derivation the header
    uses), else the deck object's own ``deck_hash``, else ``None``."""
    if path is not None:
        digest = snapshot_deck_hash(path)
        if digest is not None:
            return digest
    digest = getattr(deck, "deck_hash", None)
    return digest if isinstance(digest, str) and digest else None


def _table_opponent_paths(
    store: StudioStore | None,
    deck_dir: Path,
    pod: str,
    opponent_ids: Sequence[str] | None,
    taken_deck_ids: set[str],
    *,
    allow_unreleased_seats: bool = False,
) -> list[Path]:
    """The opponents' deck files: precons from the repository, Studio deck states (E15 Q6)
    as snapshot files in the series folder. With ``store`` the snapshots are written (start);
    without, they must already be there (resume). Unknown is an error, never a stand-in."""
    if opponent_ids is None or not any(is_revision_ref(str(o)) for o in opponent_ids):
        return resolve_opponent_paths(
            pod, opponent_ids, allow_unreleased_seats=allow_unreleased_seats
        )
    ids = [str(o).strip() for o in opponent_ids]
    # the whole table against the lock, before the split: the precons alone are fewer (#1708)
    validate_released_seat_count(len(ids), allow_unreleased_seats=allow_unreleased_seats)
    if len(set(ids)) != len(ids):
        raise ValueError("Gegner-Decks dürfen nicht doppelt vorkommen")
    precons = [o for o in ids if not is_revision_ref(o)]
    precon_paths = iter(
        resolve_opponent_paths(pod, precons, allow_unreleased_seats=allow_unreleased_seats)
        if precons
        else []
    )
    paths: list[Path] = []
    for index, oid in enumerate(ids):
        if not is_revision_ref(oid):
            paths.append(next(precon_paths))
            continue
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", oid)[:80]
        path = deck_dir / f"opponent-{index}-{safe}.json"
        if store is None:
            if not path.is_file():
                raise FileNotFoundError(f"Gegner-Snapshot {path.name} fehlt (nicht fortsetzbar)")
        else:
            snap = _snapshot_for_ref(store, oid)
            _preflight_snapshot_cards(f"Gegner-Deck {oid}", snap)
            if str(snap["deck_id"]) in taken_deck_ids:  # e.g. another state of the same deck
                snap["deck_id"] = f"{snap['deck_id']}--opp{index}"
            _write_json_atomic(path, snap)
        paths.append(path)
        taken_deck_ids.add(load_rules_deck_snapshot(path).deck_id)
    return paths


def _snapshot_for_ref(store: StudioStore, ref_id: str) -> dict[str, object]:
    """Convert a stored ``rev@...`` revision OR ``repo:<stem>`` baseline into a Rules snapshot."""
    if ref_id.startswith("repo:"):
        entries = resolve_repo_baseline_cards(store, ref_id)
        rows = list_rows(store, entries)
        commanders = [
            str(row["engine_name"] or row["oracle_name"])
            for row in rows
            if row["zone"] == "commander"
        ]
        stem = ref_id.split(":", 1)[1]
        digest = hashlib.sha256(
            json.dumps(
                [(str(r["engine_name"]), int(r["quantity"]), str(r["zone"])) for r in rows],
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()
        return {
            "deck_id": f"repo-{stem}",
            "name": f"Referenz ({stem})",
            "studio_revision_id": ref_id,
            "studio_deck_hash": digest,
            "commander": {
                "commanders": commanders,
                "uses_partner": len(commanders) > 1,
                "commander_identity_override": None,
            },
            "cards": [
                {
                    "oracle_name": str(row["engine_name"] or row["oracle_name"]),
                    "quantity": int(str(row["quantity"])),
                    "zone": str(row["zone"]),
                }
                for row in rows
            ],
        }
    return lab_snapshot(store, ref_id)


def _preflight_pool_wall_limit(opponent_count: int) -> None:
    """Refuse, before anything is written, a table the series pool has no wall-clock limit for.

    Tables of 2 to 8 seats each carry an explicit conservative wall-clock limit in
    ``table_spec.GAME_WALL_LIMIT_SECONDS``; any seat count outside 2 to 8 raises ``ValueError``
    here without guessing."""
    from .game_pool import series_pool_enabled
    from .table_spec import game_wall_limit_seconds

    if series_pool_enabled(opponent_count + 1):
        game_wall_limit_seconds(opponent_count + 1)


def _preflight_snapshot_cards(label: str, snapshot: dict[str, object]) -> None:
    preflight_snapshot_cards(label, snapshot)


def _snapshot_file(folder: Path, prefix: str, ref_id: str, snapshot: Mapping[str, object]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", ref_id)[:80] or prefix
    path = folder / f"{prefix}-{safe}.json"
    _write_json_atomic(path, dict(snapshot))
    return path


def arms_need_neutral_ids(base_deck_id: str, variant_deck_id: str) -> bool:
    """Whether the two arms must be played as ``<id>--base`` and ``<id>--variant``.

    Exposures of a pair are told apart by deck id, so equal ids need it. So do ids of which
    only one names a handwritten deck guide (or each another): the pilot's deck plan is looked
    up by deck id, and the pair would compare two playing plans instead of two lists. Under
    the neutral ids both arms get the plan derived from their own list.
    """
    return base_deck_id == variant_deck_id or (
        guide_id_for(base_deck_id) != guide_id_for(variant_deck_id)
    )


def align_variant_file(
    base_deck: RulesDeckInput,
    variant_deck: RulesDeckInput,
    variant_snap: Mapping[str, object],
    variant_path: Path,
) -> tuple[RulesDeckInput, SlotAlignment]:
    """Rewrite the variant's deck file with its cards in the baseline's library slots.

    Studio snapshots list cards by name, so a swap that crosses the alphabet moves every
    card in between to another slot and the two games of a pair share no library shuffle.
    The engine reads the deck file (``recorded_game_player`` passes paths), so the file
    itself gets the aligned main-zone order (``align_to_baseline_slots`` of the engine
    lane); every other entry stays as it was. The cards are exactly the variant's.
    """
    aligned, alignment = align_to_baseline_slots(base_deck, variant_deck)
    raw_cards = variant_snap.get("cards")
    entries = [e for e in raw_cards if isinstance(e, dict)] if isinstance(raw_cards, list) else []
    runs: list[dict[str, object]] = []
    for name in aligned.mainboard:
        last = runs[-1] if runs else None
        if last is not None and last["oracle_name"] == name:
            last["quantity"] = int(str(last["quantity"])) + 1
        else:
            runs.append({"oracle_name": name, "quantity": 1, "zone": "main"})
    others = [e for e in entries if e.get("zone") not in (None, "main")]
    _write_json_atomic(variant_path, {**variant_snap, "cards": [*others, *runs]})
    reloaded = load_rules_deck_snapshot(variant_path)
    if reloaded.mainboard != aligned.mainboard:
        raise ValueError("aligned variant deck file does not reload in the aligned order")
    return reloaded, alignment


def _write_json_atomic(path: Path, payload: Mapping[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        replace_file_atomic(tmp, path)
    finally:
        with contextlib.suppress(OSError):
            if tmp.exists():
                tmp.unlink()


def pilot_change_message(
    preloaded: Mapping[tuple[str, int, int], paired_comparison.PlayedGame], current: str
) -> str | None:
    """Why an interrupted series cannot go on with the current pilot, or None (#1658).

    Games already played with another pilot (or before the fingerprint existed) would meet
    games of the current pilot in one comparison; that is never counted together."""
    others = [
        str(pilot_identity(exposure) or "unknown")
        for played in preloaded.values()
        if (exposure := played.get("exposure")) is not None and pilot_identity(exposure) != current
    ]
    if not others:
        return None
    return (
        f"nicht fortsetzbar: {len(others)} gespeicherte Partien dieser Serie stammen von einem "
        f"anderen Piloten ({', '.join(o[:20] for o in sorted(set(others)))}) als dem aktuellen "
        f"({current[:20]}); Partien verschiedener Piloten werden nie zusammengezählt. "
        "Bitte die Serie neu starten."
    )


def summarize_worker_health(records: Sequence[Mapping[str, object]]) -> dict[str, object]:
    """Summarize per-JVM/worker game, censor, and timeout counts with outlier flags (#1921)."""
    buckets: dict[str, dict[str, int]] = {}
    for rec in records:
        raw_id = rec.get("worker_id") or rec.get("jvm_id") or rec.get("worker") or "worker-0"
        wid = str(raw_id)
        entry = buckets.setdefault(wid, {"games": 0, "censored": 0, "timeouts": 0})
        entry["games"] += 1
        err = rec.get("error")
        err_kind = str(rec.get("error_kind") or "").lower()
        failure_class = rec.get("failure_class")
        is_censored = (
            bool(rec.get("censored"))
            or rec.get("status") == "censored"
            or bool(err)
            or bool(failure_class)
        )
        if is_censored:
            entry["censored"] += 1
        if (
            err_kind == "timeout"
            or (isinstance(err, str) and "timeout" in err.lower())
            or (isinstance(failure_class, str) and "timeout" in failure_class.lower())
        ):
            entry["timeouts"] += 1

    pool_games = sum(b["games"] for b in buckets.values())
    pool_censored = sum(b["censored"] for b in buckets.values())
    pool_rate = round(pool_censored / pool_games, 4) if pool_games > 0 else 0.0
    threshold = max(0.25, 2.0 * pool_rate)
    workers_out: list[dict[str, object]] = []
    outlier_count = 0
    for wid in sorted(buckets):
        b = buckets[wid]
        g = b["games"]
        c = b["censored"]
        t = b["timeouts"]
        rate = round(c / g, 4) if g > 0 else 0.0
        is_outlier = g >= 2 and rate > threshold
        if is_outlier:
            outlier_count += 1
        workers_out.append(
            {
                "worker_id": wid,
                "games": g,
                "censored": c,
                "timeouts": t,
                "censored_rate": rate,
                "outlier": is_outlier,
                "outlier_label": "Ausreißer" if is_outlier else None,
                "outlier_reason": (
                    f"Zensurrate {round(rate * 100.0, 1)} % > Grenze {round(threshold * 100.0, 1)} %"
                    if is_outlier
                    else None
                ),
            }
        )
    return {
        "workers": workers_out,
        "pool_games": pool_games,
        "pool_censored": pool_censored,
        "pool_censored_rate": pool_rate,
        "outlier_threshold": round(threshold, 4),
        "outlier_count": outlier_count,
    }


class _ValidatorKwargs(TypedDict):
    """Typed identity bindings for ``validate_played_game`` (#2226)."""

    expected_revision_id: str | None
    expected_deck_hash: str | None
    expected_opponent_revision_ids: dict[str, str | None]
    expected_opponent_deck_hashes: dict[str, str | None]
    expected_engine_commit: str | None
    expected_bridge_jar_sha256: str | None
    expected_bridge_qualification_state: str | None
    expected_pilot: str | None
    expected_decision_policy: str | None
    expected_game_id: str | None
    expected_game_key: str | None


class PairedSeriesJob:
    """In-memory + on-disk handle for one background paired A-vs-B comparison series."""

    def __init__(
        self,
        *,
        series_id: str,
        data_folder: Path,
        base_ref: str,
        variant_ref: str,
        base_deck: RulesDeckInput,
        variant_deck: RulesDeckInput,
        opponents: Sequence[RulesDeckInput],
        paths_by_deck_id: Mapping[str, Path],
        pod_name: str,
        seeds: list[int],
        tested_seats: list[int],
        budget_pairs: int,
        look_every_pairs: int,
        threshold_pp: float,
        significance_level: float = paired_comparison.DEFAULT_SIGNIFICANCE_LEVEL,
        play_override: paired_comparison.PairPlayer | None = None,
        workers: int | None = None,
        games_per_jvm: int | None = None,
        engine: SeriesEngine | None = None,
        bridge_sha: str | None = None,
        qualification: Mapping[str, object] | None = None,
        slot_alignment: SlotAlignment | None = None,
        purpose: str = "unspecified",
        run_mode: run_modes.RunMode | None = None,
        stop_rule: run_modes.StopRule | None = None,
        player_count: int | None = None,
        opponent_ids: Sequence[str] | None = None,
        raw_slot_alignment: dict[str, object] | None = None,
        created_at: str | None = None,
        preloaded_games: dict[tuple[str, int, int], paired_comparison.PlayedGame] | None = None,
        experiment: Mapping[str, object] | None = None,
        table: Mapping[str, object] | None = None,
        table_hash: str | None = None,
        record_pilot_audit: bool = False,
        reuse_baseline: bool = False,
        identity_legacy: bool = False,
        look_design: LookDesign = LEGACY_DESIGN,
        active_run_seconds: float | None = 0.0,
    ) -> None:
        self.series_id = series_id
        self.active_run_seconds: float | None = _valid_elapsed_seconds(active_run_seconds)
        self._run_monotonic_start: float | None = None
        #: The experiment this series plays (B2, #1658): id, plan SHA and table hash.
        self.experiment = dict(experiment) if experiment is not None else None
        #: Optional canonical table spec and its hash (S1, #1660), forwarded to pool tasks/manifest.
        self.table: dict[str, object] | None = (
            copy.deepcopy(dict(table)) if table is not None else None
        )
        self.table_hash: str | None = (
            str(table_hash).strip() or None if table_hash is not None else None
        )
        self.record_pilot_audit = bool(record_pilot_audit)
        self.reuse_baseline = bool(reuse_baseline)
        self.data_folder = data_folder
        self.base_ref = base_ref
        self.variant_ref = variant_ref
        self.base_deck = base_deck
        self.variant_deck = variant_deck
        self.opponents = list(opponents)
        self.opponent_ids = list(opponent_ids) if opponent_ids is not None else None
        self.paths_by_deck_id = dict(paths_by_deck_id)
        self.pod_name = pod_name
        self.seeds = list(seeds)
        self.tested_seats = list(tested_seats)
        _table_size = player_count if player_count is not None else 1 + len(self.opponents)
        if (
            not self.tested_seats
            or len(set(self.tested_seats)) != len(self.tested_seats)
            or any(
                type(seat) is not int or not 0 <= seat < _table_size for seat in self.tested_seats
            )
        ):
            raise ValueError(
                "tested_seats must be unique seats of the table "
                f"(got {self.tested_seats}, table size {_table_size})"
            )
        if len(set(self.seeds)) != len(self.seeds):
            raise ValueError("seeds must be unique (a repeated seed would double-count its pairs)")
        self.budget_pairs = budget_pairs
        #: The exact budget-bound ordered plan (#2226 S1): every progress,
        #: preload, live and final unit set derives from this list.
        self.plan_units: list[tuple[int, int]] = ordered_plan_units(
            self.seeds, self.tested_seats, budget_pairs
        )
        self._plan_unit_set = set(self.plan_units)
        self.look_every_pairs = look_every_pairs
        self.threshold_pp = threshold_pp
        self.significance_level = significance_level
        self.play_override = play_override
        self.workers, requested_batch = checked_series_settings(workers, games_per_jvm)
        self.engine = engine
        self.games_per_jvm = engine.games_per_jvm if engine is not None else requested_batch
        self.bridge_jar_sha256 = bridge_sha
        table_size = player_count if player_count is not None else 1 + len(self.opponents)
        self.bridge_qualification = apply_seat_range_qualification(
            dict(qualification) if qualification is not None else bridge_qualification(),
            table_size,
        )
        self.estimate = estimate_series_duration(
            budget_pairs,
            workers=self.workers,
            games_per_jvm=self.games_per_jvm,
            seats_per_seed=len(tested_seats),
            table_size=table_size,
        )
        #: Consecutive seeds on purpose: the engine starts the game at seat ``seed % players``
        #: (``full_game``), so a run of consecutive seeds balances the turn order.
        self.seed_plan: dict[str, object] = {
            "purpose": purpose,
            **(
                {
                    "run_mode": run_mode,
                    "stop_rule": stop_rule or run_modes.RUN_MODE_PRESETS[run_mode]["stop_rule"],
                }
                if run_mode
                else {}
            ),
            "first_seed": self.seeds[0] if self.seeds else None,
            "last_seed": self.seeds[-1] if self.seeds else None,
            "seeds_planned": len(self.seeds),
            "seed_rule": "consecutive",
            "player_count": table_size,
            "starting_seat_rule": "seed % player_count",
        }
        #: The stop design (#2490). A stored series without one keeps the old union design.
        self.look_design = look_design
        if look_design != LEGACY_DESIGN:
            self.seed_plan["look_design"] = look_design.to_dict()
        #: How the variant's library was lined up with the base's; ``None`` only for a
        #: series written before the alignment existed (its pairs share no shuffle).
        self.slot_alignment: dict[str, object] | None = (
            dict(raw_slot_alignment)
            if raw_slot_alignment is not None
            else (slot_alignment.model_dump() if slot_alignment is not None else None)
        )
        self.preloaded_games: dict[tuple[str, int, int], paired_comparison.PlayedGame] = (
            dict(preloaded_games) if preloaded_games else {}
        )
        # The arms' expected revision/hash, bound from the job refs and the deck
        # snapshot files at job start (#2226); unknown stays None, never guessed.
        self._expected_revision_ids: dict[str, str | None] = {
            "base": _expected_revision_id(self.base_ref),
            "variant": _expected_revision_id(self.variant_ref),
        }
        self._expected_deck_hashes: dict[str, str | None] = {
            arm: _expected_deck_hash(deck, self.paths_by_deck_id.get(deck.deck_id))
            for arm, deck in (("base", base_deck), ("variant", variant_deck))
        }
        # Opponent deck states are bound too (#2226 S3 G1): revision from the
        # opponent ref (when it is one), hash from the opponent snapshot.
        _opp_refs = list(opponent_ids) if opponent_ids is not None else []
        self._expected_opponent_revision_ids: dict[str, str | None] = {
            deck.deck_id: (
                _expected_revision_id(_opp_refs[index]) if index < len(_opp_refs) else None
            )
            for index, deck in enumerate(self.opponents)
        }
        self._expected_opponent_deck_hashes: dict[str, str | None] = {
            deck.deck_id: _expected_deck_hash(deck, self.paths_by_deck_id.get(deck.deck_id))
            for deck in self.opponents
        }
        # Engine/bridge/pilot/policy/game-id expectations bind only the real
        # engine path; a play override is a stand-in whose games can never
        # be qualified, so they stay UNKNOWN instead of censored (#2226 S3).
        self._real_engine_path = play_override is None and (
            engine is not None or bridge_sha is not None
        )
        self._expected_engine_commit = (
            canonical_xmage_engine_pin() if self._real_engine_path else None
        )
        self._expected_bridge_jar_sha256 = bridge_sha if self._real_engine_path else None
        _qual_state = self.bridge_qualification.get("status")
        self._expected_bridge_qualification_state = (
            str(_qual_state) if self._real_engine_path and isinstance(_qual_state, str) else None
        )
        self._expected_pilot = (
            f"fp:{header_pilot_fingerprint()}" if self._real_engine_path else None
        )
        self._expected_decision_policy = studio_policy_version() if self._real_engine_path else None
        #: Plan-bound game keys of the running player (#2226): set in ``run``
        #: from the window player's planned tasks; None (no binding) before
        #: that, so a reused game can never verify unbound.
        self._expected_game_key_fn: Callable[[str, int, int], str | None] | None = None
        #: The stored identity plan (#2226 S3 G6): resume compares snapshot
        #: files against these bindings instead of deriving expectations
        #: from the very files that could have been replaced.
        self.identity_plan: dict[str, object] = {
            "plan_units": [[seed, seat] for seed, seat in self.plan_units],
            "expected_revision_ids": dict(self._expected_revision_ids),
            "expected_deck_hashes": dict(self._expected_deck_hashes),
            "expected_opponent_revision_ids": dict(self._expected_opponent_revision_ids),
            "expected_opponent_deck_hashes": dict(self._expected_opponent_deck_hashes),
            "expected_engine_commit": self._expected_engine_commit,
            "expected_bridge_jar_sha256": self._expected_bridge_jar_sha256,
            "expected_bridge_qualification_state": self._expected_bridge_qualification_state,
            "expected_pilot": self._expected_pilot,
            "expected_decision_policy": self._expected_decision_policy,
            "legacy": bool(identity_legacy),
        }
        # Preloaded games are plan-bound identity-checked before they can
        # count anywhere (#2226): extra progress outside the budget-bound
        # plan and duplicate game ids are rejected explicitly; an invalid
        # exposure inside the plan is dropped and replayed; a recorded
        # failure stays censored.
        _deck_ids = {"base": base_deck.deck_id, "variant": variant_deck.deck_id}
        _opponent_ids = [deck.deck_id for deck in self.opponents]
        _seen_game_ids: dict[str, tuple[str, int, int]] = {}
        _kept: dict[tuple[str, int, int], paired_comparison.PlayedGame] = {}
        for key, played in self.preloaded_games.items():
            if key[0] not in _deck_ids or (key[1], key[2]) not in self._plan_unit_set:
                raise ValueError(f"Fortschritt {key} liegt außerhalb des Plans (nicht fortsetzbar)")
            if not isinstance(played, Mapping):
                continue
            _exposure = played.get("exposure")
            if isinstance(_exposure, Mapping) and _exposure.get("game_id"):
                _gid = str(_exposure["game_id"])
                if _gid in _seen_game_ids and _seen_game_ids[_gid] != key:
                    raise ValueError(f"Doppelte Spiel-ID {_gid} im Fortschritt (nicht fortsetzbar)")
                _seen_game_ids[_gid] = key
            _problem = paired_comparison.validate_played_game(
                played,
                seed=key[1],
                seat=key[2],
                deck_id=_deck_ids[key[0]],
                opponent_ids=_opponent_ids,
                **self._expected_kwargs(key[0], key[1], key[2]),
            )[1]
            _failure = played.get("failure_class")
            if _problem is None or (
                _exposure is None and isinstance(_failure, str) and bool(_failure)
            ):
                _kept[key] = played
        self.preloaded_games = _kept

        self.status = "pending"
        self.pairs_attempted = len(
            {
                (seed, seat)
                for seed, seat in self.plan_units
                if ("base", seed, seat) in self.preloaded_games
                and ("variant", seed, seat) in self.preloaded_games
            }
        )
        self.created_at = created_at or now_utc()
        self.started_at: str | None = None
        self.run_started_at: str | None = None
        self.ended_at: str | None = None
        self.error: str | None = None
        self.result: paired_comparison.PairedComparison | None = None
        #: The series at its latest planned look (a descriptive interim, #1828); live view only,
        #: never written to the series file and never read by the deck series or maturity readers.
        self.interim: dict[str, object] | None = None
        #: After a cancel: the last look as a partial result ("unplanned stop, descriptive only").
        #: Live view only like ``interim``; a series that did not end ``completed`` has no result.
        self.result_partial: dict[str, object] | None = None
        #: Variant games the running series copied instead of playing them (#2523).
        self._games_derived: Callable[[], int] = lambda: 0
        self._last_look: paired_comparison.LookSnapshot | None = None
        self._cancel_requested = False
        #: Games the engine has played to their end: the ones taken over from disk plus those
        #: announced during this run. A progress count that comes before the pair is complete.
        self._games_played: set[tuple[str, int, int]] = {
            key
            for key, played in self.preloaded_games.items()
            if played.get("exposure") is not None and played.get("failure_class") is None
        }
        self._played_at_run_start = len(self._games_played)
        self._live_games: dict[tuple[str, int, int], paired_comparison.PlayedGame] = dict(
            self.preloaded_games
        )
        self._lock = threading.Lock()
        self._persist_lock = threading.Lock()
        self._progress_lock = threading.Lock()
        #: The games folder that holds this series' id reservation (None: no process-wide claim)
        self.reserved_in: Path | None = None

    def _expected_game_id(self, arm: str, seed: int, seat: int) -> str | None:
        return f"{self.series_id}-{arm}-s{seed}-t{seat}" if self._real_engine_path else None

    def _expected_kwargs(self, arm: str, seed: int, seat: int) -> _ValidatorKwargs:
        """The identity bindings every validator call of this job shares."""
        return {
            "expected_revision_id": self._expected_revision_ids[arm],
            "expected_deck_hash": self._expected_deck_hashes[arm],
            "expected_opponent_revision_ids": self._expected_opponent_revision_ids,
            "expected_opponent_deck_hashes": self._expected_opponent_deck_hashes,
            "expected_engine_commit": self._expected_engine_commit,
            "expected_bridge_jar_sha256": self._expected_bridge_jar_sha256,
            "expected_bridge_qualification_state": self._expected_bridge_qualification_state,
            "expected_pilot": self._expected_pilot,
            "expected_decision_policy": self._expected_decision_policy,
            "expected_game_id": self._expected_game_id(arm, seed, seat),
            "expected_game_key": (
                self._expected_game_key_fn(arm, seed, seat)
                if self._expected_game_key_fn is not None
                else None
            ),
        }

    def _shared_expected_kwargs(self) -> dict[str, object]:
        """Bindings without the per-arm/per-unit fields, for series calls."""
        return {
            "expected_revision_ids": self._expected_revision_ids,
            "expected_deck_hashes": self._expected_deck_hashes,
            "expected_opponent_revision_ids": self._expected_opponent_revision_ids,
            "expected_opponent_deck_hashes": self._expected_opponent_deck_hashes,
            "expected_engine_commit": self._expected_engine_commit,
            "expected_bridge_jar_sha256": self._expected_bridge_jar_sha256,
            "expected_bridge_qualification_state": self._expected_bridge_qualification_state,
            "expected_pilot": self._expected_pilot,
            "expected_decision_policy": self._expected_decision_policy,
        }

    def release_reservation(self) -> None:
        """Give the id claim of ``start_series`` back (#1737); safe to call twice."""
        folder, self.reserved_in = self.reserved_in, None
        if folder is not None:
            series_reservation.release(folder, self.series_id)

    def series_file(self) -> Path:
        return games_folder(self.data_folder) / f"{self.series_id}.paired.json"

    def progress_file(self) -> Path:
        return games_folder(self.data_folder) / "paired_decks" / self.series_id / "progress.jsonl"

    def lock_file(self) -> Path:
        return games_folder(self.data_folder) / "paired_decks" / self.series_id / "running.lock"

    def _write_lock(self) -> None:
        path = self.lock_file()
        pid = os.getpid()
        payload: dict[str, object] = {
            "series_id": self.series_id,
            "pid": pid,
            "started_at": now_utc(),
            "heartbeat": time.time(),
        }
        start_time = series_reservation.process_start_time(pid)
        if start_time is not None:
            payload["pid_start_time"] = start_time
        _write_json_atomic(path, payload)

    def _release_lock(self) -> None:
        with contextlib.suppress(OSError):
            self.lock_file().unlink(missing_ok=True)

    def _repair_progress_tail_locked(self) -> None:
        """Make the progress file appendable again (caller holds ``_progress_lock``).

        A crash can leave the final line torn (no trailing newline). A tail that
        still parses as complete JSON is a finished record missing only its
        newline: terminate it, never duplicate it. Any other tail is a fragment:
        truncate it away so the replayed game overwrites it instead of the
        fragment becoming a malformed complete line on the next resume (#2226).
        """
        path = self.progress_file()
        if not path.is_file():
            return
        raw = path.read_bytes()
        if not raw or raw.endswith(b"\n"):
            return
        cut = raw.rfind(b"\n") + 1
        try:
            tail = json.loads(raw[cut:].decode("utf-8"))
        except ValueError:
            tail = None
        if isinstance(tail, dict) and {"arm", "seed", "seat", "played"} <= set(tail):
            with path.open("ab") as handle:
                handle.write(b"\n")
        else:
            # A fragment, or JSON that is no progress record: truncate so
            # the replayed game overwrites it instead of blocking resume.
            with path.open("r+b") as handle:
                handle.truncate(cut)

    def _ensure_progress_newline(self) -> None:
        with self._progress_lock:
            self._repair_progress_tail_locked()

    def _append_game_result(
        self, arm: str, seed: int, seat: int, played: paired_comparison.PlayedGame
    ) -> None:
        """Record one game result once (#2226): re-appending the identical result is a
        no-op; a conflicting result for the same unit is rejected explicitly
        and never overwrites the first record (in memory or on disk), so it
        can take no credit. An out-of-budget-plan key is rejected. The file is
        written before the in-memory dict, so a failed write leaves no record
        behind and the same append can be retried. One lock covers the check, the
        file and the dict."""
        if arm not in ("base", "variant") or (seed, seat) not in self._plan_unit_set:
            raise ValueError(
                f"Fortschritt {(arm, seed, seat)} liegt außerhalb des Plans (nicht fortsetzbar)"
            )
        key = (arm, seed, seat)
        with self._progress_lock:
            with self._lock:
                existing = self._live_games.get(key)
                if existing is not None:
                    if existing == played:
                        return  # exact idempotent retry
                    # A conflicting repeat is quarantined explicitly: the
                    # first record stays, no new credit is taken (#2226 S2).
                    raise ValueError(
                        f"Widersprüchlicher doppelter Fortschritt {key} (nicht fortsetzbar)"
                    )
                _exposure = played.get("exposure") if isinstance(played, Mapping) else None
                if isinstance(_exposure, Mapping) and _exposure.get("game_id"):
                    _gid = str(_exposure["game_id"])
                    for _other_key, _other in self._live_games.items():
                        _other_exp = _other.get("exposure") if isinstance(_other, Mapping) else None
                        if (
                            isinstance(_other_exp, Mapping)
                            and str(_other_exp.get("game_id")) == _gid
                            and _other_key != key
                        ):
                            raise ValueError(
                                f"Doppelte Spiel-ID {_gid} im Fortschritt (nicht fortsetzbar)"
                            )
            line = json.dumps(
                {"arm": arm, "seed": seed, "seat": seat, "played": played},
                ensure_ascii=False,
            )
            path = self.progress_file()
            path.parent.mkdir(parents=True, exist_ok=True)
            self._repair_progress_tail_locked()
            with path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
                handle.flush()
            with self._lock:
                self._live_games[key] = played
                if played.get("failure_class") is not None:
                    self._games_played.discard(key)
        self._write_lock()

    def mark_game_played(self, arm: str, seed: int, seat: int) -> None:
        """Count one game of this series as played by the engine (progress only).

        Extra progress outside the budget-bound plan is rejected, never
        counted (#2226 S1).
        """
        if arm not in ("base", "variant") or (seed, seat) not in self._plan_unit_set:
            raise ValueError(
                f"Fortschritt {(arm, seed, seat)} liegt außerhalb des Plans (nicht fortsetzbar)"
            )
        with self._lock:
            self._games_played.add((arm, seed, seat))
        self.persist()

    def cancel(self) -> None:
        with self._lock:
            self._cancel_requested = True

    def is_cancelled(self) -> bool:
        with self._lock:
            return self._cancel_requested

    def on_look(self, snapshot: paired_comparison.LookSnapshot) -> None:
        """Keep the latest planned look as the live interim (called by the series, read-only)."""
        observed_at = now_utc()
        view = look_interim_view(snapshot, budget_pairs=self.budget_pairs, observed_at=observed_at)
        with self._lock:
            self._last_look = snapshot
            self.interim = view

    def clear_look(self) -> None:
        """Drop stale interim look data when derivation is refuted and the series recounts (#2523)."""
        with self._lock:
            self._last_look = None
            self.interim = None

    def _partial_from_last_look(self) -> dict[str, object] | None:
        """The partial result of a cancelled series: its last look, flagged, or None before any."""
        with self._lock:
            look = self._last_look
        if look is None:
            return None
        partial: dict[str, object] = dict(look)
        partial["partial"] = True
        partial["partial_reason"] = "cancelled"
        partial["identity_acceptance"] = paired_comparison.read_result_identity_acceptance(
            partial, counts_as_result=False
        )
        partial["pairs_budget"] = self.budget_pairs
        partial["observed_at"] = now_utc()
        return partial

    def persist(self) -> None:
        with self._persist_lock:
            _write_json_atomic(self.series_file(), self.to_dict(live=False))

    def execution_metadata(self) -> dict[str, object]:
        engine = self.engine
        return {
            "workers": self.workers,
            "games_per_jvm": self.games_per_jvm,
            "serial_gc": engine.serial_gc if engine is not None else False,
            "appcds": engine.appcds if engine is not None else False,
            "record_pilot_audit": self.record_pilot_audit,
            "reuse_baseline": self.reuse_baseline,
        }

    def _build_live_paired_views(
        self,
    ) -> tuple[dict[str, object] | None, list[dict[str, object]]]:
        """Compute live interim paired metrics and seed-pair table rows (caller holds lock)."""
        if self.result is not None and isinstance(self.result.get("pairs"), list):
            pairs_raw = self.result.get("pairs") or []
            rows: list[dict[str, object]] = []
            for p in pairs_raw:
                if not isinstance(p, Mapping):
                    continue
                rows.append(
                    {
                        "seed": p.get("seed"),
                        "seat": int(p["seat"]) + 1 if type(p.get("seat")) is int else None,
                        "base_game_id": p.get("base_game_id"),
                        "variant_game_id": p.get("variant_game_id"),
                        "base_credit": p.get("base_credit"),
                        "variant_credit": p.get("variant_credit"),
                        "difference": p.get("difference"),
                        "status": "paired",
                        **_copy_mark(p),
                    }
                )
            return None, rows

        # Live credit uses the same plan-bound validator as the final result
        # (#2226), over the planned units within budget only: an invalid game is
        # shown censored with its reason and never counted.
        plan_units = self.plan_units
        deck_ids = {"base": self.base_deck.deck_id, "variant": self.variant_deck.deck_id}
        opponent_ids = [deck.deck_id for deck in self.opponents]
        rows = []
        complete_clusters: list[tuple[int, float]] = []
        base_wins = 0.0
        variant_wins = 0.0
        variant_only = 0
        baseline_only = 0
        tied = 0
        censored = 0
        seen_game_ids: set[str] = set()
        evidences: list[dict[str, object]] = []
        result_blockers: set[str] = set()
        provenance_seen: dict[str, str] = {}
        for seed, seat in plan_units:
            plays = {arm: self._live_games.get((arm, seed, seat)) for arm in ("base", "variant")}
            if plays["base"] is None and plays["variant"] is None:
                continue
            credits: dict[str, float | None] = {}
            errors: dict[str, str | None] = {}
            game_ids: dict[str, str | None] = {}
            for arm in ("base", "variant"):
                play = plays[arm]
                exposure = play.get("exposure") if isinstance(play, Mapping) else None
                game_ids[arm] = (
                    str(exposure["game_id"])
                    if isinstance(exposure, Mapping) and exposure.get("game_id")
                    else None
                )
                if play is None:
                    credits[arm], errors[arm] = None, None
                    continue
                credits[arm], errors[arm] = paired_comparison.validate_played_game(
                    play,
                    seed=seed,
                    seat=seat,
                    deck_id=deck_ids[arm],
                    opponent_ids=opponent_ids,
                    **self._expected_kwargs(arm, seed, seat),
                )
                evidences.append(
                    paired_comparison.identity_evidence(
                        play,
                        seat=seat,
                        expected_deck_id=deck_ids[arm],
                        expected_seed=seed,
                        expected_opponent_ids=opponent_ids,
                        **self._expected_kwargs(arm, seed, seat),
                    )
                )
                game_id = game_ids[arm]
                if errors[arm] is None and game_id is not None:
                    if game_id in seen_game_ids:
                        credits[arm], errors[arm] = None, "DuplicateGameId"
                    else:
                        seen_game_ids.add(game_id)
                if errors[arm] is None and isinstance(exposure, Mapping):
                    # Mixed provenance censors the differing game live, the
                    # same refusal the final run makes (#2226 S3 G4).
                    from .card_outcomes import pilot_identity as _pilot_identity

                    _prov = {
                        "engine_commit": exposure.get("engine_commit"),
                        "bridge_jar_sha256": exposure.get("bridge_jar_sha256"),
                        "bridge_qualification_state": exposure.get("bridge_qualification_state"),
                        "pilot": _pilot_identity(exposure),
                        "decision_policy": exposure.get("decision_policy"),
                    }
                    for _field, _value in _prov.items():
                        if not isinstance(_value, str) or not _value:
                            continue
                        if _field in provenance_seen and provenance_seen[_field] != _value:
                            credits[arm], errors[arm] = None, "MixedProvenance"
                        else:
                            provenance_seen.setdefault(_field, _value)
            base_play, variant_play = plays["base"], plays["variant"]
            if (
                credits["base"] is not None
                and credits["variant"] is not None
                and base_play is not None
                and variant_play is not None
            ):
                pair_problem = paired_comparison._pair_identity_problem(
                    base_play,
                    variant_play,
                    seat,
                )
                if pair_problem is not None:
                    credits = {"base": None, "variant": None}
                    errors = {"base": pair_problem, "variant": pair_problem}
            bc, vc = credits["base"], credits["variant"]
            if bc is not None and vc is not None:
                diff = round(vc - bc, 4)
                base_wins += bc
                variant_wins += vc
                if diff > 0:
                    variant_only += 1
                elif diff < 0:
                    baseline_only += 1
                else:
                    tied += 1
                complete_clusters.append((seed, diff))
                rows.append(
                    {
                        "seed": seed,
                        "seat": seat + 1,
                        "base_game_id": game_ids["base"],
                        "variant_game_id": game_ids["variant"],
                        "base_credit": bc,
                        "variant_credit": vc,
                        "difference": diff,
                        "status": "paired",
                    }
                )
            else:
                rejected = {reason for reason in errors.values() if reason is not None}
                is_censored = bool(rejected)
                if is_censored:
                    censored += 1
                    result_blockers.update(rejected)
                if base_play is None or variant_play is None:
                    result_blockers.add("MissingCounterpart")
                rows.append(
                    {
                        "seed": seed,
                        "seat": seat + 1,
                        "base_game_id": game_ids["base"],
                        "variant_game_id": game_ids["variant"],
                        "base_credit": None,
                        "variant_credit": None,
                        "difference": None,
                        "status": "censored" if is_censored else "pending",
                        "base_error": errors["base"],
                        "variant_error": errors["variant"],
                    }
                )

        n_pairs = len(complete_clusters)
        interim: dict[str, object] | None = None
        if self.status in ("pending", "running", "cancelled", "interrupted"):
            if n_pairs > 0:
                interval, _, _ = cluster_difference_stats(complete_clusters)
                b_rate = round(base_wins / n_pairs, 4)
                v_rate = round(variant_wins / n_pairs, 4)
                b_lo, b_hi = wilson_score_interval(base_wins, n_pairs)
                v_lo, v_hi = wilson_score_interval(variant_wins, n_pairs)
                diff_pp = round((variant_wins - base_wins) / n_pairs * 100.0, 2)
                ci_pp = (
                    [round(float(interval.low) * 100.0, 2), round(float(interval.high) * 100.0, 2)]
                    if interval is not None
                    else None
                )
                interim = {
                    "data_class": DataClass.SIMULATED_RESULT.value,
                    "pairs_completed": n_pairs,
                    "pairs_budget": self.budget_pairs,
                    "pairs_censored": censored,
                    "base_rate": b_rate,
                    "variant_rate": v_rate,
                    "base_ci95_pp": [round(b_lo * 100.0, 1), round(b_hi * 100.0, 1)],
                    "variant_ci95_pp": [round(v_lo * 100.0, 1), round(v_hi * 100.0, 1)],
                    "difference_pp": diff_pp,
                    "difference_ci95_pp": ci_pp,
                    "variant_only_wins": variant_only,
                    "baseline_only_wins": baseline_only,
                    "tied_pairs": tied,
                    "plan_units": [[seed, seat] for seed, seat in plan_units],
                    "identity_acceptance": paired_comparison.summarize_identity_evidence(
                        evidences,
                        legacy=bool(self.identity_plan.get("legacy")),
                        pairs_accepted=n_pairs,
                        result_blockers=result_blockers,
                    ),
                }
            else:
                interim = {
                    "data_class": DataClass.SIMULATED_RESULT.value,
                    "pairs_completed": 0,
                    "pairs_budget": self.budget_pairs,
                    "pairs_censored": censored,
                    "base_rate": None,
                    "variant_rate": None,
                    "base_ci95_pp": None,
                    "variant_ci95_pp": None,
                    "difference_pp": None,
                    "difference_ci95_pp": None,
                    "variant_only_wins": 0,
                    "baseline_only_wins": 0,
                    "tied_pairs": 0,
                    "plan_units": [[seed, seat] for seed, seat in plan_units],
                    "identity_acceptance": paired_comparison.summarize_identity_evidence(
                        evidences,
                        legacy=bool(self.identity_plan.get("legacy")),
                        pairs_accepted=n_pairs,
                        result_blockers=result_blockers,
                    ),
                }
        if interim is not None and self.status in ("pending", "cancelled", "interrupted"):
            interim["identity_acceptance"] = paired_comparison.read_result_identity_acceptance(
                interim, counts_as_result=False
            )
        return interim, rows

    def to_dict(self, *, live: bool = True) -> dict[str, object]:
        return self._serialize_payload(live=live)

    def _serialize_payload(
        self, *, live: bool, persisted_status: str | None = None
    ) -> dict[str, object]:
        """Build the final disk snapshot without publishing status before the write."""
        with self._lock:
            status = self.status if persisted_status is None else persisted_status
            res = self.result
            bridge_shas = (
                list(res.get("bridge_jar_sha256s", []))
                if res
                else ([self.bridge_jar_sha256] if self.bridge_jar_sha256 else [])
            )
            qual_states = (
                list(res.get("bridge_qualification_states", []))
                if res
                else (
                    [str(self.bridge_qualification.get("status"))]
                    if self.bridge_qualification.get("status")
                    else []
                )
            )
            raw_player_count = self.seed_plan.get("player_count")
            table_size = (
                raw_player_count
                if isinstance(raw_player_count, int) and not isinstance(raw_player_count, bool)
                else (1 + len(self.opponents) if self.opponents else None)
            )
            seat_fields = seat_qualification_fields(table_size)
            outside_seats = bool(seat_fields["outside_qualified_seat_range"])
            covered = (
                bool(res.get("covered_by_sealed_epoch")) and not outside_seats
                if res is not None
                else False
            )
            validity_block = (
                res.get("validity_block")
                if isinstance(res, dict) and isinstance(res.get("validity_block"), dict)
                else build_validity_block(
                    seat_curve=compute_seat_curve(
                        [],
                        table_size=table_size,
                    ),
                    pilot_fingerprint=header_pilot_fingerprint(),
                    pods=self.pod_name,
                    engine_version=None,
                    pilot_omissions=None,
                )
            )
            consistency_table = (
                res.get("consistency_table")
                if isinstance(res, dict) and isinstance(res.get("consistency_table"), dict)
                else None
            )
            payload: dict[str, object] = {
                "schema": SCHEMA_PAIRED_JOB,
                "series_id": self.series_id,
                "status": status,
                "base_ref": self.base_ref,
                "variant_ref": self.variant_ref,
                "base_deck_id": self.base_deck.deck_id,
                "variant_deck_id": self.variant_deck.deck_id,
                "pod": self.pod_name,
                "opponent_ids": list(self.opponent_ids) if self.opponent_ids is not None else None,
                "opponent_deck_ids": [deck.deck_id for deck in self.opponents],
                "budget_pairs": self.budget_pairs,
                "plan_units": [[seed, seat] for seed, seat in self.plan_units],
                "identity_plan": self.identity_plan,
                "look_every_pairs": self.look_every_pairs,
                "tested_seats": list(self.tested_seats),
                "threshold_pp": self.threshold_pp,
                "significance_level": self.significance_level,
                "pairs_attempted": self.pairs_attempted,
                "games_played": len(
                    {
                        key
                        for key in self._games_played
                        if key[0] in ("base", "variant") and (key[1], key[2]) in self._plan_unit_set
                    }
                ),
                "games_planned_max": 2 * self.budget_pairs,
                "created_at": self.created_at,
                "started_at": self.started_at,
                "ended_at": self.ended_at,
                "active_run_seconds": (
                    round(
                        self.active_run_seconds
                        + max(0.0, time.monotonic() - self._run_monotonic_start),
                        3,
                    )
                    if self.active_run_seconds is not None and self._run_monotonic_start is not None
                    else self.active_run_seconds
                ),
                "error": self.error,
                "estimate": self.estimate,
                "slot_alignment": self.slot_alignment,
                "seed_plan": self.seed_plan,
                "execution": self.execution_metadata(),
                "bridge_jar_sha256": bridge_shas[0]
                if len(bridge_shas) == 1
                else self.bridge_jar_sha256,
                "bridge_jar_sha256s": bridge_shas,
                "bridge_qualification_states": qual_states,
                "bridge_qualification": self.bridge_qualification,
                "covered_by_sealed_epoch": covered,
                **seat_fields,
                "experiment": self.experiment,
                "validity_block": validity_block,
                "consistency_table": consistency_table,
                "table": self.table,
                "table_hash": self.table_hash,
                "result": res,
            }
            acceptance = (
                paired_comparison.read_stored_series_identity_acceptance(
                    payload, counts_as_result=status == "completed"
                )
                if res is not None
                else paired_comparison.summarize_identity_evidence(
                    [], legacy=bool(self.identity_plan.get("legacy"))
                )
            )
            payload["identity_acceptance"] = acceptance
            if res is not None:
                payload["result"] = {**res, "identity_acceptance": acceptance}
            if live:
                interim_comparison, seed_pairs = self._build_live_paired_views()
                payload["summary_partial"] = (
                    self.status in ("pending", "running", "cancelled", "interrupted")
                    and res is None
                )
                payload["interim_comparison"] = interim_comparison
                if interim_comparison is not None:
                    payload["identity_acceptance"] = interim_comparison["identity_acceptance"]
                payload["seed_pairs"] = seed_pairs
                if (
                    res is not None and status == "completed"
                ):  # read, never stored: a stored series gets it the same way
                    payload["decision_aid"] = decision_aid(
                        res, purpose=self.seed_plan.get("purpose")
                    )
                payload["interim"] = self.interim if res is None else None
                payload["result_partial"] = self.result_partial if res is None else None
                payload["observed_at"] = now_utc()
                payload["games_derived"] = self._games_derived()
                payload["run_started_at"] = self.run_started_at
                payload["games_played_at_run_start"] = (
                    self._played_at_run_start if self.run_started_at is not None else None
                )
                payload["worker_health"] = summarize_worker_health(list(self._live_games.values()))
            return payload

    def run(self) -> None:
        try:
            withdraw_block = _experiment_withdraw_block(self.data_folder, self.experiment)
            if withdraw_block is not None:
                with self._lock:
                    self.status = "cancelled"
                    self.error = withdraw_block
                    self.ended_at = now_utc()
                self.persist()
                return
            self._write_lock()
            self._ensure_progress_newline()
            with self._lock:
                self.status = "running"
                self.started_at = self.started_at or now_utc()
                self.run_started_at = now_utc()
                self._played_at_run_start = len(self._games_played)
                self._run_monotonic_start = time.monotonic()
                self.error = None
            self.persist()

            def _on_pair_done(count: int) -> None:
                with self._lock:
                    self.pairs_attempted = max(self.pairs_attempted, count)
                self.persist()

            player = paired_comparison.parallel_window_player(
                self.data_folder,
                series_id=self.series_id,
                base_deck=self.base_deck,
                variant_deck=self.variant_deck,
                opponents=self.opponents,
                paths_by_deck_id=self.paths_by_deck_id,
                seeds=self.seeds,
                tested_seats=self.tested_seats,
                budget_pairs=self.budget_pairs,
                look_every_pairs=self.look_every_pairs,
                workers=self.workers,
                games_per_jvm=self.games_per_jvm,
                command=self.engine.command if self.engine is not None else None,
                play_single=self.play_override,
                is_cancelled=self.is_cancelled,
                on_pair_done=_on_pair_done,
                cancel_error_factory=lambda: SeriesCancelledError("Serie vom Benutzer abgebrochen"),
                preloaded=self.preloaded_games,
                on_game_result=self._append_game_result,
                on_game_played=self.mark_game_played,
                table=self.table,
                table_hash=self.table_hash,
                record_pilot_audit=self.record_pilot_audit,
                reuse_baseline=self.reuse_baseline,
                **self._shared_expected_kwargs(),  # type: ignore[arg-type]
            )
            self._expected_game_key_fn = player.expected_game_key
            self._games_derived = player.games_derived

            final_status = "failed"
            final_result: paired_comparison.PairedComparison | None = None
            final_pairs_attempted: int | None = None
            final_error: str | None = None
            final_ended_at: str | None = None
            final_partial: dict[str, object] | None = None

            try:
                result = paired_comparison.run_comparison_series(
                    base_deck_id=self.base_deck.deck_id,
                    variant_deck_id=self.variant_deck.deck_id,
                    seeds=self.seeds,
                    tested_seats=self.tested_seats,
                    budget_pairs=self.budget_pairs,
                    look_every_pairs=self.look_every_pairs,
                    threshold_pp=self.threshold_pp,
                    significance_level=self.significance_level,
                    play=player,
                    opponent_ids=[deck.deck_id for deck in self.opponents],
                    series_id=self.series_id if self._real_engine_path else None,
                    identity_legacy=bool(self.identity_plan.get("legacy")),
                    expected_game_keys=player.expected_game_key,
                    look_design=self.look_design,
                    **self._shared_expected_kwargs(),  # type: ignore[arg-type]
                    audit_data_folder=self.data_folder if self.record_pilot_audit else None,
                    on_look=self.on_look,
                    on_reset_look=self.clear_look,
                    execution={
                        "series_id": self.series_id,
                        "command": "studio web paired-series",
                        "base_ref": self.base_ref,
                        "variant_ref": self.variant_ref,
                        "pod": self.pod_name,
                        "rotate_seats": len(self.tested_seats) > 1,
                        "look_every_pairs": self.look_every_pairs,
                        "budget_pairs": self.budget_pairs,
                        "games_dir": str(games_folder(self.data_folder)),
                        "slot_alignment": self.slot_alignment,
                        "seed_plan": self.seed_plan,
                        **self.execution_metadata(),
                    },
                )
                pool_summary = player.pool_summary()
                if pool_summary is not None:
                    result["execution"] = {**result["execution"], "pool": pool_summary}
                reuse_summary = player.baseline_reuse_summary()
                if reuse_summary is not None:
                    result["baseline_reuse"] = reuse_summary
                final_result = result
                pairs_played = result.get("pairs_played")
                final_pairs_attempted = int(pairs_played) if pairs_played else None
                final_status = "completed"
                final_ended_at = now_utc()
            except SeriesCancelledError as exc:
                final_status = "cancelled"
                final_error = str(exc)
                final_ended_at = now_utc()
                final_partial = self._partial_from_last_look()
            except Exception as exc:
                final_status = "failed"
                final_error = str(exc)
                final_ended_at = now_utc()
            finally:
                try:
                    player.close()  # the worker processes and their bridge JVMs end with the series
                finally:
                    self._release_lock()
                    with self._persist_lock:
                        with self._lock:
                            if final_result is not None:
                                self.result = final_result
                            if final_pairs_attempted is not None:
                                self.pairs_attempted = final_pairs_attempted
                            if final_error is not None:
                                self.error = final_error
                            if final_partial is not None:
                                self.result_partial = final_partial
                            if self.active_run_seconds is not None and (
                                self._run_monotonic_start is not None
                            ):
                                self.active_run_seconds = round(
                                    self.active_run_seconds
                                    + max(0.0, time.monotonic() - self._run_monotonic_start),
                                    3,
                                )
                            self._run_monotonic_start = None
                            self.ended_at = final_ended_at or now_utc()
                        payload = self._serialize_payload(live=False, persisted_status=final_status)
                        try:
                            _write_json_atomic(self.series_file(), payload)
                        finally:
                            self.release_reservation()
                            with self._lock:
                                self.status = final_status
        except Exception as exc:
            should_persist = False
            with self._lock:
                if self.active_run_seconds is not None and self._run_monotonic_start is not None:
                    self.active_run_seconds = round(
                        self.active_run_seconds
                        + max(0.0, time.monotonic() - self._run_monotonic_start),
                        3,
                    )
                self._run_monotonic_start = None
                if self.status in ("pending", "running"):  # it failed before its first game
                    self.status = "failed"
                    self.error = str(exc) or type(exc).__name__
                    self.ended_at = now_utc()
                    should_persist = True
            if should_persist:
                with contextlib.suppress(Exception):
                    self._release_lock()
                with contextlib.suppress(Exception):
                    self.persist()  # preserve the original startup error for callers
            raise
        finally:
            self.release_reservation()


PAIRED_ID_ATTEMPTS = 1000
_EXPERIMENT_ID_RE = re.compile(r"^exp-[A-Za-z0-9_-]{1,90}$")


def _experiment_withdraw_block(target_folder: Path | None, experiment: object) -> str | None:
    """Fail-closed check whether an experiment-linked series was withdrawn (Owner 5a, #1658)."""
    if experiment is None:
        return None
    if not isinstance(experiment, dict):
        return "ungültige Experiment-Verknüpfung (nicht fortsetzbar)"
    exp_id = experiment.get("experiment_id")
    if not isinstance(exp_id, str) or not _EXPERIMENT_ID_RE.fullmatch(exp_id):
        return "ungültige Experiment-ID (nicht fortsetzbar)"
    if target_folder is None:
        return "Datenordner fehlt für Experiment-Prüfung (nicht fortsetzbar)"
    withdraw_path = games_folder(target_folder) / "experiments" / exp_id / "withdraw.json"
    if withdraw_path.exists() or withdraw_path.is_symlink():
        return f"Experiment {exp_id} wurde zurückgezogen (nicht fortsetzbar)"
    return None


def _paired_id_in_use(claims: Path, series_id: str) -> bool:
    """True when a paired series already owns ``series_id`` on disk (#1737)."""
    return (claims / f"{series_id}.paired.json").exists() or (
        claims / "paired_decks" / series_id
    ).exists()


def _stored_identity_plan_problem(
    raw: Mapping[str, object],
    *,
    plan_units: list[tuple[int, int]],
    deck_hashes: Mapping[str, str | None],
    opponent_deck_hashes: Mapping[str, str | None] | None = None,
) -> str | None:
    """Why stored identity bindings disagree with the files on disk (#2226 G6).

    ``None`` when the series carries no identity plan (legacy: resumable as
    exploratory, never qualified) or when every stored binding matches.
    A replaced snapshot with the same deck id changes its hash and is
    caught here instead of the expectation following the replacement.
    """
    plan = raw.get("identity_plan")
    if not isinstance(plan, dict):
        return None
    stored_units = plan.get("plan_units")
    if stored_units != [[seed, seat] for seed, seat in plan_units]:
        return "gespeicherte Plan-Einheiten weichen vom Budget-Plan ab"
    for field, current in (
        ("expected_deck_hashes", deck_hashes),
        ("expected_opponent_deck_hashes", opponent_deck_hashes),
    ):
        stored = plan.get(field)
        if current is None or not isinstance(stored, dict):
            continue
        for key, value in stored.items():
            if value is not None and current.get(str(key)) != value:
                return f"gespeicherte Identität {field}[{key}] weicht von der Datei ab"
    return None


class PairedSeriesManager:
    """Thread-safe registry for background paired overnight comparison jobs."""

    def __init__(self) -> None:
        self._jobs: dict[str, PairedSeriesJob] = {}
        self._seq = 0
        self._lock = threading.Lock()

    def start_series(
        self,
        store: StudioStore,
        data_folder: str | Path,
        *,
        base_revision_id: str,
        variant_revision_id: str,
        pod: str = "precon",
        opponent_ids: Sequence[str] | None = None,
        budget_pairs: int = 20,
        look_every_pairs: int = 4,
        base_seed: int = 1000,
        rotate_seats: bool = True,
        threshold_pp: float = paired_comparison.DEFAULT_THRESHOLD_PP,
        significance_level: float = paired_comparison.DEFAULT_SIGNIFICANCE_LEVEL,
        workers: int | None = None,
        games_per_jvm: int | None = None,
        play_override: paired_comparison.PairPlayer | None = None,
        purpose: str = "unspecified",
        run_mode: run_modes.RunMode | None = None,
        stop_rule: run_modes.StopRule | None = None,
        allow_unreleased_seats: bool = False,
        experiment: Mapping[str, object] | None = None,
        table_size: int | None = None,
        table: Mapping[str, object] | None = None,
        table_hash: str | None = None,
        record_pilot_audit: bool = False,
        reuse_baseline: bool = False,
        look_design: Mapping[str, object] | None = None,
    ) -> PairedSeriesJob:
        """Start a paired series. ``table_size`` (seats, 2 to 8) sizes a pod preset's table:
        the preset's first ``table_size - 1`` opponents sit down, and the series records them
        by id. Without it a preset seats its four-seat table as before. With explicit
        ``opponent_ids`` it must match their count. The seat lock applies in every case."""
        data_path = Path(data_folder).resolve()
        # For an indexed experiment, the validated plan owns its purpose and schedule.
        if run_mode is not None and experiment is None:
            preset = run_modes.RUN_MODE_PRESETS[run_mode]
            purpose = str(preset["purpose"])
            if preset["stop_rule"] == "fixed_n":
                look_every_pairs = budget_pairs
        if purpose not in SERIES_PURPOSES:
            raise ValueError(f"purpose muss eines von {', '.join(SERIES_PURPOSES)} sein")
        if base_revision_id.strip() == variant_revision_id.strip():
            raise ValueError("Basis und Variante müssen zwei verschiedene Stände sein")
        if (
            not paired_comparison.MIN_BUDGET_PAIRS
            <= budget_pairs
            <= paired_comparison.MAX_BUDGET_PAIRS
        ):
            raise ValueError(
                f"budget_pairs muss zwischen {paired_comparison.MIN_BUDGET_PAIRS} und "
                f"{paired_comparison.MAX_BUDGET_PAIRS} liegen"
            )
        if look_every_pairs < 1:
            raise ValueError("look_every_pairs muss mindestens 1 sein")
        if table_size is not None:
            validate_released_seat_count(
                table_size - 1, allow_unreleased_seats=allow_unreleased_seats
            )
            if opponent_ids is None:
                opponent_ids = list(pod_opponent_ids(pod, table_size - 1))
            elif len(opponent_ids) + 1 != table_size:
                raise ValueError(
                    f"ein Tisch mit {table_size} Sitzen braucht {table_size - 1} Gegner, "
                    f"angegeben sind {len(opponent_ids)}"
                )
        if opponent_ids is not None:
            validate_released_seat_count(
                len(opponent_ids), allow_unreleased_seats=allow_unreleased_seats
            )
        if (
            play_override is None
            and not record_pilot_audit  # a pilot-audit series never uses the pool
            and (opponent_ids is not None or pod in POD_PRESETS)
        ):
            # (an unknown pod is refused later with its own message, not as "1 seat")
            _preflight_pool_wall_limit(
                len(opponent_ids) if opponent_ids is not None else len(POD_PRESETS[pod])
            )
        used_workers, used_batch = checked_series_settings(workers, games_per_jvm)

        engine: SeriesEngine | None = None
        if play_override is None:
            engine = series_engine(data_path, used_batch)
            if engine is None:
                state = engine_state(data_path)
                raise RuntimeError(str(state.get("reason") or "Engine ist nicht bereitgestellt"))

        base_snap = _snapshot_for_ref(store, base_revision_id.strip())
        variant_snap = _snapshot_for_ref(store, variant_revision_id.strip())
        validate_commander_snapshot_size(base_snap)
        validate_commander_snapshot_size(variant_snap)
        _preflight_snapshot_cards("Basis-Deck", base_snap)
        _preflight_snapshot_cards("Varianten-Deck", variant_snap)

        if opponent_ids is None or not any(is_revision_ref(str(o)) for o in opponent_ids):
            # precons only: checked before anything is written
            resolve_opponent_paths(pod, opponent_ids, allow_unreleased_seats=allow_unreleased_seats)

        claims = games_folder(data_path)
        series_id: str | None = None
        deck_dir: Path | None = None
        with self._lock:
            series_reservation.reap_stale(claims)
            second = int(time.time())
            for _ in range(PAIRED_ID_ATTEMPTS):
                self._seq += 1
                seq = self._seq
                digest = hashlib.sha256(
                    f"{base_revision_id}|{variant_revision_id}|{base_seed}|{seq}".encode()
                ).hexdigest()[:8]
                candidate = f"paired-{second}-{seq}-{digest}"
                if candidate in self._jobs or _paired_id_in_use(claims, candidate):
                    continue
                if not series_reservation.claim_unless_used(
                    claims, candidate, lambda sid: _paired_id_in_use(claims, sid)
                ):
                    continue
                candidate_dir = claims / "paired_decks" / candidate
                try:
                    candidate_dir.mkdir(parents=True, exist_ok=False)
                except FileExistsError:
                    series_reservation.release(claims, candidate)
                    continue
                except BaseException:
                    series_reservation.release(claims, candidate)
                    raise
                series_id = candidate
                deck_dir = candidate_dir
                break
        if series_id is None or deck_dir is None:
            raise RuntimeError(
                f"Keine freie Serien-Kennung für paired-{second}-* nach {PAIRED_ID_ATTEMPTS} "
                "Versuchen; keine Serie gestartet und nichts überschrieben"
            )

        job: PairedSeriesJob | None = None
        registered = False
        persisted = False
        try:
            base_path = _snapshot_file(deck_dir, "base", base_revision_id, base_snap)
            variant_path = _snapshot_file(deck_dir, "variant", variant_revision_id, variant_snap)

            base_deck = load_rules_deck_snapshot(base_path)
            variant_deck = load_rules_deck_snapshot(variant_path)
            if arms_need_neutral_ids(base_deck.deck_id, variant_deck.deck_id):
                base_snap["deck_id"] = f"{base_deck.deck_id}--base"
                variant_snap["deck_id"] = f"{variant_deck.deck_id}--variant"
                base_path = _snapshot_file(deck_dir, "base", base_revision_id, base_snap)
                variant_path = _snapshot_file(
                    deck_dir, "variant", variant_revision_id, variant_snap
                )
                base_deck = load_rules_deck_snapshot(base_path)
                variant_deck = load_rules_deck_snapshot(variant_path)
            variant_deck, alignment = align_variant_file(
                base_deck, variant_deck, variant_snap, variant_path
            )
            opp_paths = _table_opponent_paths(
                store,
                deck_dir,
                pod,
                opponent_ids,
                {base_deck.deck_id, variant_deck.deck_id},
                allow_unreleased_seats=allow_unreleased_seats,
            )
            opponents = [load_rules_deck_snapshot(p) for p in opp_paths]

            paths_by_deck_id: dict[str, Path] = {
                base_deck.deck_id: base_path,
                variant_deck.deck_id: variant_path,
            }
            for deck, path in zip(opponents, opp_paths, strict=True):
                paths_by_deck_id[deck.deck_id] = path

            table_size = 1 + len(opponents)
            rotation = rotation_plan(
                table_size, budget_pairs, rotate_seats=rotate_seats, first_seed=int(base_seed)
            )
            tested_seats = [int(seat) for seat in cast(list[int], rotation["tested_seats"])]
            seeds = [int(base_seed) + i for i in range(cast(int, rotation["seeds_planned"]))]

            jar_sha = (
                command_bridge_jar_sha256(data_path, engine.command) if engine is not None else None
            )
            job = PairedSeriesJob(
                series_id=series_id,
                data_folder=data_path,
                base_ref=base_revision_id,
                variant_ref=variant_revision_id,
                base_deck=base_deck,
                variant_deck=variant_deck,
                opponents=opponents,
                paths_by_deck_id=paths_by_deck_id,
                pod_name=pod,
                seeds=seeds,
                tested_seats=tested_seats,
                budget_pairs=budget_pairs,
                look_every_pairs=look_every_pairs,
                threshold_pp=threshold_pp,
                significance_level=significance_level,
                play_override=play_override,
                workers=used_workers,
                games_per_jvm=used_batch,
                engine=engine,
                bridge_sha=jar_sha,
                qualification=apply_seat_range_qualification(bridge_qualification(), table_size),
                slot_alignment=alignment,
                purpose=purpose,
                run_mode=run_mode,
                stop_rule=stop_rule,
                player_count=table_size,
                opponent_ids=opponent_ids,
                experiment=experiment,
                table=table,
                table_hash=table_hash,
                record_pilot_audit=record_pilot_audit,
                reuse_baseline=reuse_baseline,
                look_design=(
                    design_from(look_design)
                    if look_design is not None
                    else current_look_design(
                        budget_pairs,
                        seats_per_seed=len(tested_seats),
                        table_size=table_size,
                        purpose=purpose,
                    )
                ),
            )
            job.reserved_in = claims
            job.persist()
            persisted = True
            with self._lock:
                self._jobs[series_id] = job
                registered = True

            thread = threading.Thread(target=job.run, daemon=True)
            thread.start()
        except BaseException:
            if registered:
                with self._lock:
                    self._jobs.pop(series_id, None)
            if persisted and job is not None:
                with contextlib.suppress(OSError):
                    job.series_file().unlink(missing_ok=True)
            shutil.rmtree(deck_dir, ignore_errors=True)
            if job is not None:
                job.release_reservation()
            else:
                series_reservation.release(claims, series_id)
            raise
        return job

    @staticmethod
    def _is_pid_alive(pid: int) -> bool:
        return series_reservation.is_pid_alive(pid)

    @classmethod
    def _is_lock_alive(cls, lock_path: Path) -> bool:
        if not lock_path.is_file():
            return False
        try:
            data = json.loads(lock_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        return series_reservation.is_lock_data_alive(data)

    @classmethod
    def _is_disk_resumable(cls, raw: dict[str, object], target_folder: Path | None = None) -> bool:
        # Strict (#2226): a recorded arm deck id that is not a non-empty string
        # is not resumable. Filtering it out would skip that arm's progress
        # identity check here while resume_series validates against the
        # snapshot deck id and raises. An absent id is a legacy series (resume
        # binds the snapshot), so only present values are judged.
        deck_ids: dict[str, str] = {}
        for arm in ("base", "variant"):
            if f"{arm}_deck_id" not in raw:
                continue
            value = raw[f"{arm}_deck_id"]
            if not isinstance(value, str) or not value:
                return False
            deck_ids[arm] = value
        opp_deck_ids = raw.get("opponent_deck_ids")
        if (
            not isinstance(opp_deck_ids, list)
            or not opp_deck_ids
            or not all(isinstance(x, str) and x for x in opp_deck_ids)
        ):
            return False
        seed_plan = raw.get("seed_plan")
        if not isinstance(seed_plan, dict):
            return False
        if type(seed_plan.get("first_seed")) is not int:
            return False
        seeds_planned = seed_plan.get("seeds_planned")
        if type(seeds_planned) is not int or seeds_planned < 1:
            return False
        tested_seats = raw.get("tested_seats")
        if (
            not isinstance(tested_seats, list)
            or not tested_seats
            or not all(type(s) is int for s in tested_seats)
            or len(set(tested_seats)) != len(tested_seats)
            or any(not 0 <= s <= len(opp_deck_ids) for s in tested_seats)
        ):
            return False
        budget_pairs = raw.get("budget_pairs")
        if type(budget_pairs) is not int or budget_pairs < 1:
            return False
        threshold_pp = raw.get("threshold_pp")
        if not isinstance(threshold_pp, (int, float)) or isinstance(threshold_pp, bool):
            return False
        err = raw.get("error")
        if isinstance(err, str) and (
            "mixed " in err
            or "abweichen" in err
            or "nicht fortsetzbar" in err
            or DETERMINISM_VIOLATION in err
        ):
            return False
        if raw.get("experiment") is not None and (
            _experiment_withdraw_block(target_folder, raw.get("experiment")) is not None
        ):
            return False
        if target_folder is not None and isinstance(raw.get("series_id"), str):
            sid = str(raw["series_id"])
            try:
                if series_violation(target_folder, sid) is not None:
                    return False
                if series_key_problem(target_folder, sid) is not None:
                    return False  # recorded with another game key version: start a new series
            except (ManifestMismatch, OSError, ValueError):
                return False
            deck_dir = games_folder(target_folder) / "paired_decks" / sid
            base_files = sorted(deck_dir.glob("base-*.json"))
            variant_files = sorted(deck_dir.glob("variant-*.json"))
            if len(base_files) != 1 or len(variant_files) != 1:
                return False
            # A progress file that does not validate against the budget-bound
            # plan (extra unit, duplicate conflict/game id, malformed line,
            # wrong identity) is not resumable (#2226).
            first_seed = seed_plan.get("first_seed")
            try:
                plan_units = ordered_plan_units(
                    [int(first_seed) + i for i in range(int(seeds_planned))],  # type: ignore[arg-type]
                    [int(seat) for seat in tested_seats],
                    int(budget_pairs),
                )
            except ValueError:
                return False
            if (
                _stored_identity_plan_problem(
                    raw,
                    plan_units=plan_units,
                    deck_hashes={
                        arm: _expected_deck_hash(None, sorted(deck_dir.glob(f"{arm}-*.json"))[0])
                        for arm in ("base", "variant")
                    },
                )
                is not None
            ):
                return False
            _identity_plan = raw.get("identity_plan")
            _stored_map = _identity_plan if isinstance(_identity_plan, dict) else {}

            def _stored_bindings(key: str) -> dict[str, str | None] | None:
                value = _stored_map.get(key)
                if not isinstance(value, dict):
                    return None
                return {str(k): v if isinstance(v, str) else None for k, v in value.items()}

            try:
                cls._load_progress_jsonl(
                    deck_dir / "progress.jsonl",
                    plan_units=set(plan_units),
                    deck_ids=deck_ids or None,
                    opponent_ids=[str(x) for x in opp_deck_ids],
                    expected_revision_ids={
                        arm: _expected_revision_id(raw.get(f"{arm}_ref"))
                        for arm in ("base", "variant")
                    },
                    expected_deck_hashes={
                        arm: _expected_deck_hash(None, sorted(deck_dir.glob(f"{arm}-*.json"))[0])
                        for arm in ("base", "variant")
                    },
                    expected_opponent_revision_ids=_stored_bindings(
                        "expected_opponent_revision_ids"
                    ),
                    expected_opponent_deck_hashes=_stored_bindings("expected_opponent_deck_hashes"),
                )
            except ValueError:
                return False
        return True

    @classmethod
    def _normalize_disk_series(
        cls, raw: dict[str, object], target_folder: Path | None = None
    ) -> dict[str, object]:
        out = dict(raw)
        seed_plan = raw.get("seed_plan")
        if isinstance(seed_plan, dict):
            out["seed_plan"] = seed_plan_with_linked_method(seed_plan, target_folder, raw)
        status = out.get("status")
        if status in {"running", "pending"}:
            sid = out.get("series_id")
            if (
                target_folder is not None
                and isinstance(sid, str)
                and cls._is_lock_alive(
                    games_folder(target_folder) / "paired_decks" / sid / "running.lock"
                )
            ):
                out["status"] = "running"
                out["resumable"] = False
            else:
                out["status"] = "interrupted"
                out["resumable"] = cls._is_disk_resumable(out, target_folder)
        elif status in {"cancelled", "failed"}:
            out["resumable"] = cls._is_disk_resumable(out, target_folder)
        else:
            out["resumable"] = False

        # Legacy separation (#2226 S3): a stored result without identity
        # acceptance stays readable, labelled UNKNOWN/legacy, and is never
        # retroactively qualified.
        acceptance = paired_comparison.read_stored_series_identity_acceptance(
            out, counts_as_result=out.get("status") == "completed"
        )
        out["legacy_identity"] = acceptance.get("legacy") is True
        out["plan_units"] = paired_comparison.stored_series_plan_units(out)
        res = out.get("result")
        res_dict = {**res, "identity_acceptance": acceptance} if isinstance(res, dict) else None
        if res_dict is not None:
            out["result"] = res_dict
        out["identity_acceptance"] = acceptance
        raw_vb = (
            res_dict.get("validity_block")
            if res_dict is not None and isinstance(res_dict.get("validity_block"), dict)
            else out.get("validity_block")
        )
        if isinstance(raw_vb, dict):
            vb: dict[str, object] = dict(raw_vb)
        else:
            opp_deck_ids = out.get("opponent_deck_ids")
            opp_ids = out.get("opponent_ids")
            if isinstance(opp_deck_ids, list) and opp_deck_ids:
                table_size: int | None = 1 + len(opp_deck_ids)
            elif isinstance(opp_ids, list) and opp_ids:
                table_size = 1 + len(opp_ids)
            else:
                table_size = None
            raw_pod = out.get("pod")
            pod_str = raw_pod if isinstance(raw_pod, str) and raw_pod.strip() else None
            engine_ver: str | None = None
            if res_dict is not None:
                raw_commits = res_dict.get("engine_commits")
                if isinstance(raw_commits, list):
                    cleaned = [
                        str(c).strip() for c in raw_commits if c is not None and str(c).strip()
                    ]
                    if cleaned:
                        engine_ver = ", ".join(cleaned)
                if engine_ver is None:
                    raw_pin = res_dict.get("engine_pin")
                    if isinstance(raw_pin, str) and raw_pin.strip():
                        engine_ver = raw_pin.strip()
            vb = build_validity_block(
                seat_curve=compute_seat_curve([], table_size=table_size),
                pilot_fingerprint=None,
                pods=pod_str,
                engine_version=engine_ver,
                pilot_omissions=None,
            )
        out["validity_block"] = vb
        if res_dict is not None and out.get("status") == "completed":
            plan = out.get("seed_plan")
            out["decision_aid"] = decision_aid(
                res_dict, purpose=plan.get("purpose") if isinstance(plan, dict) else None
            )
        if res_dict is not None and not isinstance(res_dict.get("validity_block"), dict):
            out["result"] = {**res_dict, "validity_block": vb}
        if (
            res_dict is not None
            and isinstance(res_dict.get("pairs"), list)
            and "seed_pairs" not in out
        ):
            out["seed_pairs"] = [
                {
                    "seed": p.get("seed"),
                    "seat": int(p["seat"]) + 1 if type(p.get("seat")) is int else None,
                    "base_game_id": p.get("base_game_id"),
                    "variant_game_id": p.get("variant_game_id"),
                    "base_credit": p.get("base_credit"),
                    "variant_credit": p.get("variant_credit"),
                    "difference": p.get("difference"),
                    "status": "paired",
                    **_copy_mark(p),
                }
                for p in res_dict["pairs"]
                if isinstance(p, Mapping)
            ]
        return out

    @staticmethod
    def _load_progress_jsonl(
        path: Path,
        *,
        plan_units: set[tuple[int, int]] | None = None,
        deck_ids: Mapping[str, str] | None = None,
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
    ) -> dict[tuple[str, int, int], paired_comparison.PlayedGame]:
        """Load resumed progress strictly (#2226).

        A torn final fragment (no trailing newline, not parseable JSON) is
        discarded; a final line that is complete JSON without its newline is a
        finished record and loads like any other (never replayed into a
        duplicate/conflict). Every complete line must be a well-formed record
        for a planned unit of a known arm whose exposure validates against the
        plan (or a plain failure). An identical duplicate dedupes; a
        conflicting duplicate, a malformed complete line, a bad arm, an
        out-of-plan key or an identity mismatch raises ``ValueError``
        (``nicht fortsetzbar``) instead of silently winning or vanishing.
        Loading never mutates the file; the job truncates/terminates the tail
        before its next append (``_repair_progress_tail_locked``).
        """
        loaded: dict[tuple[str, int, int], paired_comparison.PlayedGame] = {}
        seen_game_ids: dict[str, tuple[str, int, int]] = {}
        if not path.is_file():
            return loaded
        raw = path.read_bytes()
        segments = raw.split(b"\n")
        if raw.endswith(b"\n"):
            segments = segments[:-1]
        elif segments:
            try:
                tail = json.loads(segments[-1].decode("utf-8"))
            except ValueError:
                segments = segments[:-1]  # torn fragment: discarded, replayed
            else:
                if not (isinstance(tail, dict) and {"arm", "seed", "seat", "played"} <= set(tail)):
                    segments = segments[:-1]  # torn non-record: discarded, replayed
        lines: list[str] = []
        for number, segment in enumerate(segments, start=1):
            try:
                lines.append(segment.decode("utf-8"))
            except UnicodeDecodeError as exc:
                raise ValueError(
                    f"Fortschrittsdatei Zeile {number} nicht lesbar (nicht fortsetzbar)"
                ) from exc
        for number, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError as exc:
                raise ValueError(
                    f"Fortschrittsdatei Zeile {number} nicht lesbar (nicht fortsetzbar)"
                ) from exc
            if not isinstance(rec, dict):
                raise ValueError(
                    f"Fortschrittsdatei Zeile {number} kein Datensatz (nicht fortsetzbar)"
                )
            arm, seed, seat, played = (
                rec.get("arm"),
                rec.get("seed"),
                rec.get("seat"),
                rec.get("played"),
            )
            if (
                arm not in ("base", "variant")
                or type(seed) is not int
                or type(seat) is not int
                or not isinstance(played, dict)
            ):
                raise ValueError(f"Fortschrittsdatei Zeile {number} ungültig (nicht fortsetzbar)")
            if plan_units is not None and (seed, seat) not in plan_units:
                raise ValueError(
                    f"Fortschritt {(arm, seed, seat)} liegt außerhalb des Plans (nicht fortsetzbar)"
                )
            if played.get("exposure") is not None and played.get("failure_class") is not None:
                raise ValueError(
                    f"Fortschritt {(arm, seed, seat)} hat Exposure und Fehler zugleich "
                    "(nicht fortsetzbar)"
                )
            if played.get("exposure") is None and not (
                isinstance(played.get("failure_class"), str) and played.get("failure_class")
            ):
                raise ValueError(
                    f"Fortschritt {(arm, seed, seat)} ist weder Exposure noch "
                    "gültiger Fehler (nicht fortsetzbar)"
                )
            if deck_ids is not None and arm in deck_ids:
                _credit, problem = paired_comparison.validate_played_game(
                    played,
                    seed=seed,
                    seat=seat,
                    deck_id=deck_ids[arm],
                    opponent_ids=opponent_ids,
                    expected_revision_id=(expected_revision_ids or {}).get(str(arm)),
                    expected_deck_hash=(expected_deck_hashes or {}).get(str(arm)),
                    expected_opponent_revision_ids=expected_opponent_revision_ids,
                    expected_opponent_deck_hashes=expected_opponent_deck_hashes,
                    expected_engine_commit=expected_engine_commit,
                    expected_bridge_jar_sha256=expected_bridge_jar_sha256,
                    expected_bridge_qualification_state=expected_bridge_qualification_state,
                    expected_pilot=expected_pilot,
                    expected_decision_policy=expected_decision_policy,
                    expected_game_id=(f"{series_id}-{arm}-s{seed}-t{seat}" if series_id else None),
                )
                if problem is not None and played.get("exposure") is not None:
                    raise ValueError(
                        f"Fortschritt {(arm, seed, seat)} verletzt die Plan-Identität "
                        f"({problem}, nicht fortsetzbar)"
                    )
            _exposure = played.get("exposure")
            if isinstance(_exposure, dict) and _exposure.get("game_id"):
                _gid = str(_exposure["game_id"])
                _key = (str(arm), seed, seat)
                if _gid in seen_game_ids and seen_game_ids[_gid] != _key:
                    raise ValueError(f"Doppelte Spiel-ID {_gid} im Fortschritt (nicht fortsetzbar)")
                seen_game_ids[_gid] = _key
            key = (str(arm), seed, seat)
            existing = loaded.get(key)
            if existing is not None:
                if existing == played:
                    continue
                raise ValueError(
                    f"Widersprüchlicher doppelter Fortschritt {key} (nicht fortsetzbar)"
                )
            loaded[key] = played  # type: ignore[assignment]
        return loaded

    def resume_series(
        self,
        data_folder: str | Path,
        series_id: str,
        *,
        workers: int | None = None,
        games_per_jvm: int | None = None,
        play_override: paired_comparison.PairPlayer | None = None,
    ) -> PairedSeriesJob:
        safe_id = validate_series_id(series_id)
        target_folder = Path(data_folder).resolve()
        with self._lock:
            existing = self._jobs.get(safe_id)
            if existing is not None and existing.status in {"pending", "running"}:
                raise RuntimeError(f"Serie {safe_id} läuft bereits (status={existing.status})")

            deck_dir = games_folder(target_folder) / "paired_decks" / safe_id
            if self._is_lock_alive(deck_dir / "running.lock"):
                raise RuntimeError(
                    f"Serie {safe_id} läuft bereits in einem aktiven Prozess (running.lock)"
                )

            disk = games_folder(target_folder) / f"{safe_id}.paired.json"
            if not disk.is_file():
                raise FileNotFoundError(f"Unbekannte Serie: {safe_id}")
            raw = json.loads(disk.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError(f"Ungültige Serien-Datei: {safe_id}")
            if raw.get("status") == "completed":
                raise RuntimeError(f"Serie {safe_id} ist bereits abgeschlossen")
            # on every path (chunked or pool): a journal with a violation ends the series for good
            violation = series_violation(target_folder, safe_id)
            if violation is not None:
                raise ValueError(f"{violation} (nicht fortsetzbar)")
            key_problem = series_key_problem(target_folder, safe_id)
            if key_problem is not None:
                # an older key version is no violation and never mixed with new games
                raise ValueError(f"{key_problem} (nicht fortsetzbar)")
            withdraw_block = _experiment_withdraw_block(target_folder, raw.get("experiment"))
            if withdraw_block is not None:
                raise ValueError(withdraw_block)

            base_files = sorted(deck_dir.glob("base-*.json"))
            variant_files = sorted(deck_dir.glob("variant-*.json"))
            if not base_files or not variant_files:
                raise FileNotFoundError(f"Deck-Snapshots für Serie {safe_id} fehlen")
            if len(base_files) != 1 or len(variant_files) != 1:
                raise ValueError(
                    f"Mehrdeutige Deck-Snapshots für Serie {safe_id} (nicht fortsetzbar)"
                )
            base_path = base_files[0]
            variant_path = variant_files[0]
            base_deck = load_rules_deck_snapshot(base_path)
            variant_deck = load_rules_deck_snapshot(variant_path)

            pod_raw = raw.get("pod")
            if not isinstance(pod_raw, str) or not pod_raw:
                raise ValueError(f"pod fehlt in Serie {safe_id} (nicht fortsetzbar)")
            pod = pod_raw
            raw_opp_ids = raw.get("opponent_ids")
            if raw_opp_ids is not None and (
                not isinstance(raw_opp_ids, list)
                or not all(isinstance(x, str) and x for x in raw_opp_ids)
            ):
                raise ValueError(f"Ungültige opponent_ids in Serie {safe_id} (nicht fortsetzbar)")
            opp_ids = list(raw_opp_ids) if isinstance(raw_opp_ids, list) else None
            opp_paths = _table_opponent_paths(
                None, deck_dir, pod, opp_ids, {base_deck.deck_id, variant_deck.deck_id}
            )
            opponents = [load_rules_deck_snapshot(path) for path in opp_paths]

            raw_opp_deck_ids = raw.get("opponent_deck_ids")
            if (
                not isinstance(raw_opp_deck_ids, list)
                or not raw_opp_deck_ids
                or not all(isinstance(x, str) and x for x in raw_opp_deck_ids)
            ):
                raise ValueError(
                    f"opponent_deck_ids fehlt in Serie {safe_id} "
                    "(Alt-Serie ohne Gegner-Bindung, nicht fortsetzbar)"
                )
            if [d.deck_id for d in opponents] != [str(x) for x in raw_opp_deck_ids]:
                raise ValueError(
                    f"Gegner-Deck-IDs in Serie {safe_id} weichen ab (nicht fortsetzbar)"
                )

            seed_plan = raw.get("seed_plan")
            if not isinstance(seed_plan, dict):
                raise ValueError(f"seed_plan fehlt in Serie {safe_id} (nicht fortsetzbar)")
            seed_plan = seed_plan_with_linked_method(seed_plan, target_folder, raw)
            recorded_mode = seed_plan.get("run_mode")
            if recorded_mode is not None and (
                not isinstance(recorded_mode, str)
                or recorded_mode not in run_modes.RUN_MODE_PRESETS
            ):
                raise ValueError(f"Unknown recorded method for series {safe_id}")
            recorded_stop_rule = seed_plan.get("stop_rule")
            if recorded_stop_rule not in (None, "fixed_n", "obf_looks"):
                raise ValueError(f"Unknown recorded stop rule for series {safe_id}")
            first_seed = seed_plan.get("first_seed")
            seeds_planned = seed_plan.get("seeds_planned")
            if type(first_seed) is not int or type(seeds_planned) is not int or seeds_planned < 1:
                raise ValueError(f"Ungültiger seed_plan in Serie {safe_id} (nicht fortsetzbar)")
            plan_players = seed_plan.get("player_count")
            if type(plan_players) is int and plan_players != 1 + len(opponents):
                raise ValueError(
                    f"Sitzanzahl ({1 + len(opponents)}) weicht vom seed_plan "
                    f"({plan_players}) ab (nicht fortsetzbar)"
                )
            seen = observed_table_sizes(raw)
            if any(size != 1 + len(opponents) for size in seen.sizes):
                # the played games' seat rows name another table: never resumed on top of them
                raise ValueError(
                    f"Sitzanzahl ({1 + len(opponents)}) weicht von den gespielten Partien "
                    f"({', '.join(map(str, seen.sizes))} Sitze) ab (nicht fortsetzbar)"
                )
            if seen.unreadable:
                raise ValueError(
                    f"Sitzanzahl der gespielten Partien in Serie {safe_id} nicht lesbar "
                    "(nicht fortsetzbar)"
                )
            seeds = [first_seed + i for i in range(seeds_planned)]

            tested_seats_raw = raw.get("tested_seats")
            if (
                not isinstance(tested_seats_raw, list)
                or not tested_seats_raw
                or not all(type(s) is int for s in tested_seats_raw)
                or len(set(tested_seats_raw)) != len(tested_seats_raw)
                or any(not 0 <= s <= len(opponents) for s in tested_seats_raw)
            ):
                raise ValueError(f"tested_seats ungültig in Serie {safe_id} (nicht fortsetzbar)")
            tested_seats = list(tested_seats_raw)

            budget_pairs = raw.get("budget_pairs")
            if type(budget_pairs) is not int or budget_pairs < 1:
                raise ValueError(f"budget_pairs fehlt in Serie {safe_id} (nicht fortsetzbar)")
            if budget_pairs > len(seeds) * len(tested_seats):
                raise ValueError(
                    f"budget_pairs übersteigt die geplanten Einheiten in Serie {safe_id} "
                    "(nicht fortsetzbar)"
                )
            look_every_pairs = raw.get("look_every_pairs")
            if type(look_every_pairs) is not int or look_every_pairs < 1:
                raise ValueError(f"look_every_pairs fehlt in Serie {safe_id} (nicht fortsetzbar)")
            threshold_raw = raw.get("threshold_pp")
            if not isinstance(threshold_raw, (int, float)) or isinstance(threshold_raw, bool):
                raise ValueError(f"threshold_pp fehlt in Serie {safe_id} (nicht fortsetzbar)")
            threshold_pp = float(threshold_raw)
            sig_raw = raw.get("significance_level")
            if not isinstance(sig_raw, (int, float)) or isinstance(sig_raw, bool):
                raise ValueError(f"significance_level fehlt in Serie {safe_id} (nicht fortsetzbar)")
            significance_level = float(sig_raw)

            paths_by_deck_id: dict[str, Path] = {
                base_deck.deck_id: base_path,
                variant_deck.deck_id: variant_path,
            }
            for deck, path in zip(opponents, opp_paths, strict=True):
                paths_by_deck_id[deck.deck_id] = path

            raw_exec = raw.get("execution")
            exec_meta = raw_exec if isinstance(raw_exec, dict) else {}
            used_workers, used_batch = checked_series_settings(
                workers if workers is not None else exec_meta.get("workers"),
                games_per_jvm if games_per_jvm is not None else exec_meta.get("games_per_jvm"),
            )

            engine: SeriesEngine | None = None
            if play_override is None:
                engine = series_engine(target_folder, used_batch)
                if engine is None:
                    state = engine_state(target_folder)
                    raise RuntimeError(
                        str(state.get("reason") or "Engine ist nicht bereitgestellt")
                    )
            jar_sha = (
                command_bridge_jar_sha256(target_folder, engine.command)
                if engine is not None
                else (str(raw["bridge_jar_sha256"]) if raw.get("bridge_jar_sha256") else None)
            )
            recorded_sha = raw.get("bridge_jar_sha256")
            if (
                isinstance(recorded_sha, str)
                and recorded_sha
                and jar_sha is not None
                and recorded_sha != jar_sha
            ):
                raise ValueError(
                    f"Bridge-JAR-SHA weicht ab ({recorded_sha[:12]} != {jar_sha[:12]}, "
                    "nicht fortsetzbar)"
                )

            raw_alignment = (
                raw.get("slot_alignment") if isinstance(raw.get("slot_alignment"), dict) else None
            )
            plan_units = ordered_plan_units(seeds, tested_seats, budget_pairs)
            _opp_refs = list(opp_ids) if opp_ids is not None else []
            _expected_opp_revisions = {
                deck.deck_id: (
                    _expected_revision_id(_opp_refs[index]) if index < len(_opp_refs) else None
                )
                for index, deck in enumerate(opponents)
            }
            _expected_opp_hashes = {
                deck.deck_id: _expected_deck_hash(deck, paths_by_deck_id.get(deck.deck_id))
                for deck in opponents
            }
            _identity_problem = _stored_identity_plan_problem(
                raw,
                plan_units=plan_units,
                deck_hashes={
                    "base": _expected_deck_hash(base_deck, base_path),
                    "variant": _expected_deck_hash(variant_deck, variant_path),
                },
                opponent_deck_hashes=_expected_opp_hashes,
            )
            if _identity_problem is not None:
                raise ValueError(f"{_identity_problem} (nicht fortsetzbar)")
            # Snapshot files must name the revision they were written from;
            # a swapped file with the same deck id is caught here (#2226 G6).
            for _deck, _ref in (
                (base_deck, raw.get("base_ref")),
                (variant_deck, raw.get("variant_ref")),
            ):
                _expected_rev = _expected_revision_id(_ref)
                _recorded_rev = snapshot_revision_id(_deck)
                if _expected_rev and _recorded_rev and _recorded_rev != _expected_rev:
                    raise ValueError(
                        f"Snapshot-Revision {_recorded_rev} weicht von {_expected_rev} ab "
                        "(nicht fortsetzbar)"
                    )
            for _index, _deck in enumerate(opponents):
                _expected_rev = _expected_opp_revisions.get(_deck.deck_id)
                _recorded_rev = snapshot_revision_id(_deck)
                if _expected_rev and _recorded_rev and _recorded_rev != _expected_rev:
                    raise ValueError(
                        f"Gegner-Snapshot-Revision {_recorded_rev} weicht von "
                        f"{_expected_rev} ab (nicht fortsetzbar)"
                    )
            _real_path = play_override is None and engine is not None
            _progress_kwargs: dict[str, object] = {
                "plan_units": set(plan_units),
                "deck_ids": {"base": base_deck.deck_id, "variant": variant_deck.deck_id},
                "opponent_ids": [deck.deck_id for deck in opponents],
                "expected_revision_ids": {
                    "base": _expected_revision_id(raw.get("base_ref")),
                    "variant": _expected_revision_id(raw.get("variant_ref")),
                },
                "expected_deck_hashes": {
                    "base": _expected_deck_hash(base_deck, base_path),
                    "variant": _expected_deck_hash(variant_deck, variant_path),
                },
                "expected_opponent_revision_ids": _expected_opp_revisions,
                "expected_opponent_deck_hashes": _expected_opp_hashes,
            }
            # The pilot-change guard keeps its specific message (#1685): it
            # runs on the plan-bound load before provenance identity, which
            # would otherwise report the same stale games less precisely.
            preloaded = self._load_progress_jsonl(
                deck_dir / "progress.jsonl",
                **_progress_kwargs,  # type: ignore[arg-type]
            )
            if play_override is None:  # games the engine played, not stand-ins of a test
                stale = pilot_change_message(preloaded, f"fp:{header_pilot_fingerprint()}")
                if stale is not None:
                    raise ValueError(stale)
            if _real_path:
                _qualification_status = bridge_qualification().get("status")
                preloaded = self._load_progress_jsonl(
                    deck_dir / "progress.jsonl",
                    **_progress_kwargs,  # type: ignore[arg-type]
                    expected_engine_commit=canonical_xmage_engine_pin(),
                    expected_bridge_jar_sha256=jar_sha,
                    expected_bridge_qualification_state=(
                        _qualification_status if isinstance(_qualification_status, str) else None
                    ),
                    expected_pilot=f"fp:{header_pilot_fingerprint()}",
                    expected_decision_policy=studio_policy_version(),
                    series_id=safe_id,
                )

            job = PairedSeriesJob(
                series_id=safe_id,
                data_folder=target_folder,
                base_ref=str(raw.get("base_ref") or base_deck.deck_id),
                variant_ref=str(raw.get("variant_ref") or variant_deck.deck_id),
                base_deck=base_deck,
                variant_deck=variant_deck,
                opponents=opponents,
                paths_by_deck_id=paths_by_deck_id,
                pod_name=pod,
                seeds=seeds,
                tested_seats=tested_seats,
                budget_pairs=budget_pairs,
                look_every_pairs=look_every_pairs,
                threshold_pp=threshold_pp,
                significance_level=significance_level,
                play_override=play_override,
                workers=used_workers,
                games_per_jvm=used_batch,
                engine=engine,
                bridge_sha=jar_sha,
                qualification=apply_seat_range_qualification(
                    bridge_qualification(), 1 + len(opponents)
                ),
                raw_slot_alignment=raw_alignment,
                purpose=str(seed_plan.get("purpose") or "unspecified"),
                run_mode=cast(run_modes.RunMode | None, recorded_mode),
                stop_rule=recorded_stop_rule,
                player_count=1 + len(opponents),
                opponent_ids=opp_ids,
                created_at=str(raw.get("created_at")) if raw.get("created_at") else None,
                preloaded_games=preloaded,
                experiment=raw_exp if isinstance(raw_exp := raw.get("experiment"), dict) else None,
                table=(
                    copy.deepcopy(raw_tbl)
                    if isinstance(raw_tbl := raw.get("table"), dict)
                    else None
                ),
                table_hash=(
                    raw_th.strip() or None
                    if isinstance(raw_th := raw.get("table_hash"), str)
                    else None
                ),
                record_pilot_audit=bool(exec_meta.get("record_pilot_audit", False)),
                reuse_baseline=bool(exec_meta.get("reuse_baseline", False)),
                identity_legacy=not isinstance(raw.get("identity_plan"), dict)
                or bool(cast(dict[str, object], raw["identity_plan"]).get("legacy")),
                look_design=design_from(seed_plan.get("look_design")),
                active_run_seconds=_resume_elapsed_seconds(raw),
            )
            job.persist()
            job._write_lock()
            self._jobs[safe_id] = job

        thread = threading.Thread(target=job.run, daemon=True)
        try:
            thread.start()
        except Exception:
            job._release_lock()
            raise
        return job

    def get_series(self, data_folder: str | Path, series_id: str) -> dict[str, object] | None:
        safe_id = validate_series_id(series_id)
        target_folder = Path(data_folder).resolve()
        with self._lock:
            job = self._jobs.get(safe_id)
        found: dict[str, object] | None = None
        if job is not None and job.data_folder == target_folder:
            found = job.to_dict()
        disk = games_folder(target_folder) / f"{safe_id}.paired.json"
        if found is None and disk.is_file():
            try:
                raw = json.loads(disk.read_text(encoding="utf-8"))
            except ValueError:
                return None
            if isinstance(raw, dict):
                found = self._normalize_disk_series(raw, target_folder)
        if found is not None:
            found["determinism_guard"] = _guard_of(target_folder, safe_id)
        return found

    def get_job(self, series_id: str) -> PairedSeriesJob | None:
        """The running (or finished) job of this process, if it started here."""
        with self._lock:
            return self._jobs.get(validate_series_id(series_id))

    def cancel_series(self, series_id: str) -> bool:
        safe_id = validate_series_id(series_id)
        with self._lock:
            job = self._jobs.get(safe_id)
        if job is None:
            return False
        job.cancel()
        return True

    def list_series(self, data_folder: str | Path) -> list[dict[str, object]]:
        target_folder = Path(data_folder).resolve()
        folder = games_folder(target_folder)
        by_id: dict[str, dict[str, object]] = {}
        if folder.is_dir():
            for path in sorted(folder.glob("paired-*.paired.json"), reverse=True)[:30]:
                with contextlib.suppress(OSError, ValueError):
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict) and isinstance(raw.get("series_id"), str):
                        by_id[str(raw["series_id"])] = self._normalize_disk_series(
                            raw, target_folder
                        )
        with self._lock:
            for sid, job in self._jobs.items():
                if job.data_folder == target_folder:
                    by_id[sid] = job.to_dict()
        items = list(by_id.values())
        items.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)
        # read field only (S1 Rest): "unbewacht n/N" and "vergleichbar" next to every listed series
        for item in items[:30]:
            item["determinism_guard"] = _guard_of(target_folder, str(item.get("series_id")))
        return items[:30]


def _guard_of(data_folder: Path, series_id: str) -> dict[str, object] | None:
    """The determinism guard of a stored series as a read field; ``None`` when unknown.

    ``unbewacht n/N`` is ``unguarded`` of ``finished``, ``vergleichbar`` is ``comparable_keys``
    (see ``series_record.series_guard``). A series without a journal (the chunked path, or
    nothing played yet) and a series whose id is no valid id give ``None``: unknown, never 0.
    A manifest or journal that cannot be read gives ``{"error": ...}``.
    """
    try:
        return series_guard(data_folder, series_id)
    except (ManifestMismatch, OSError) as error:
        return {"error": str(error)}
    except ValueError:
        return None


paired_series_manager = PairedSeriesManager()


def simulator_readiness_audit(
    store: StudioStore,
    commander_names: Sequence[str],
    *,
    cards: Sequence[RevisionCard] | None = None,
    tiers: Sequence[str] = ("S", "A"),
    available_check: Callable[[], bool] | None = None,
    status_lookup: Callable[[str], str] | None = None,
    pilot_known: Callable[[str], bool] | None = None,
) -> dict[str, object]:
    """Audit XMage engine & pilot readiness for the deck and its free Tier-S/A pool candidates (C-3).

    Fails closed to ``status = "UNKNOWN"`` when card catalogs are unreadable (never reports
    fake readiness). Never mutates scores or tiers.
    """
    check_avail = available_check or builder.sim_readiness_available
    get_status = status_lookup or builder.sim_readiness_status
    has_pilot = pilot_known or (lambda n: card_facts(n) is not None)

    if not commander_names:
        raise ValueError("commander is required")

    def _unknown_result(reason: str) -> dict[str, object]:
        return {
            "schema": SCHEMA_READINESS_AUDIT,
            "commander": list(commander_names),
            "available": False,
            "status": "UNKNOWN",
            "reason": reason,
            "deck": {"total": 0, "ready": None, "issues": []},
            "free_top_candidates": {
                "tiers": list(tiers),
                "total": 0,
                "ready": None,
                "issues": [],
                "items": [],
            },
        }

    if not check_avail():
        return _unknown_result("XMage-/Piloten-Kartendaten sind nicht lesbar.")

    if pilot_known is None:
        try:
            card_facts("__readiness_probe__")
        except (CardCatalogError, OSError, ValueError):
            return _unknown_result("Piloten-Kartenwissen ist nicht lesbar.")

    # Resolve deck cards
    deck_rows: list[Mapping[str, object]] = []
    if cards is not None and len(cards) > 0:
        deck_rows = [dict(r) for r in decks.list_rows(store, cards)]
    else:
        for base in decks.baseline_decks_for_commander(commander_names):
            with contextlib.suppress(KeyError):
                baseline = resolve_repo_baseline_cards(store, str(base["revision_id"]))
                deck_rows = [dict(r) for r in decks.list_rows(store, baseline)]
                break

    deck_seen: dict[str, dict[str, object]] = {}
    deck_card_ids: set[str] = set()
    deck_card_names: set[str] = set()
    try:
        for row in deck_rows:
            cid = str(row.get("card_id") or "")
            if cid:
                deck_card_ids.add(cid)
            eng_name = str(row.get("engine_name") or "")
            ora_name = str(row.get("oracle_name") or "")
            if eng_name:
                deck_card_names.add(eng_name)
            if ora_name:
                deck_card_names.add(ora_name)
            name = eng_name or ora_name
            if not name or name in deck_seen:
                continue
            sim_st = get_status(name)
            pilot_ok = bool(has_pilot(name))
            ok = sim_st == "OK" and pilot_ok
            deck_seen[name] = {
                "card_id": row.get("card_id"),
                "name": name,
                "zone": row.get("zone", "main"),
                "sim_status": sim_st,
                "pilot_known": pilot_ok,
                "ready": ok,
            }
    except (CardCatalogError, OSError, ValueError):
        return _unknown_result(
            "XMage-/Piloten-Kartendaten konnten nicht vollständig gelesen werden."
        )

    deck_issues = [item for item in deck_seen.values() if not item["ready"]]
    deck_ready = len(deck_seen) - len(deck_issues)

    # Free Tier S/A pool candidates not currently in deck
    _identity, _cmd_ids = builder.commander_identity(store, commander_names)
    engine_name_by_id = {
        str(r["card_id"]): str(r["engine_name"] or r["oracle_name"] or "")
        for r in store.connection.execute("SELECT card_id, engine_name, oracle_name FROM card_fact")
    }
    role_rows = store.connection.execute(
        "SELECT card_id, roles FROM ("
        "SELECT c.card_id, GROUP_CONCAT(r.role, ',') AS roles "
        "FROM card c LEFT JOIN card_role r ON r.oracle_id = c.oracle_id "
        "GROUP BY c.card_id)"
    ).fetchall()
    roles_by_id: dict[str, list[str]] = {
        str(r["card_id"]): sorted(str(r["roles"]).split(",")) if r["roles"] else []
        for r in role_rows
    }
    inv_rows = {
        str(r["card_id"]): int(r["available_lower_bound"] or 0)
        for r in store.connection.execute("SELECT card_id, available_lower_bound FROM inventory")
    }

    tier_set = {str(t).upper() for t in tiers}
    strength_res = strength_view.compute(store, commander_names[0], StrengthSettings())
    candidate_items: list[dict[str, object]] = []
    try:
        for entry in strength_res.get("cards", []):
            tier = str(entry.get("tier") or "")
            if tier not in tier_set:
                continue
            cid = str(entry.get("card_id") or "")
            cname = str(entry.get("name") or "")
            lookup_name = engine_name_by_id.get(cid) or cname
            avail = inv_rows.get(cid, 0)
            if (
                avail <= 0
                or (cid and cid in deck_card_ids)
                or cname in deck_card_names
                or lookup_name in deck_card_names
            ):
                continue
            sim_st = get_status(lookup_name)
            pilot_ok = bool(has_pilot(lookup_name))
            ok = sim_st == "OK" and pilot_ok
            candidate_items.append(
                {
                    "card_id": cid,
                    "name": cname,
                    "tier": tier,
                    "index": entry.get("index"),
                    "roles": roles_by_id.get(cid, []),
                    "available": avail,
                    "sim_status": sim_st,
                    "pilot_known": pilot_ok,
                    "ready": ok,
                }
            )
    except (CardCatalogError, OSError, ValueError):
        return _unknown_result(
            "XMage-/Piloten-Kartendaten konnten nicht vollständig gelesen werden."
        )

    tier_order = {"S": 0, "A": 1, "B": 2, "C": 3, "D": 4}

    def _cand_key(item: Mapping[str, object]) -> tuple[int, float, str]:
        idx = item.get("index")
        idx_val = float(idx) if isinstance(idx, (int, float)) else -1.0
        return (
            tier_order.get(str(item.get("tier") or ""), 9),
            -idx_val,
            str(item.get("name") or ""),
        )

    candidate_items.sort(key=_cand_key)
    cand_issues = [item for item in candidate_items if not item["ready"]]
    cand_ready = len(candidate_items) - len(cand_issues)

    overall_ok = len(deck_issues) == 0 and len(cand_issues) == 0
    return {
        "schema": SCHEMA_READINESS_AUDIT,
        "commander": list(commander_names),
        "available": True,
        "status": "OK" if overall_ok else "GAPS_FOUND",
        "deck": {
            "total": len(deck_seen),
            "ready": deck_ready,
            "issues": deck_issues,
        },
        "free_top_candidates": {
            "tiers": list(tiers),
            "total": len(candidate_items),
            "ready": cand_ready,
            "issues": cand_issues,
            "items": candidate_items,
        },
    }


__all__ = [
    "ESTIMATED_GAMES_PER_HOUR",
    "LOCAL_THROUGHPUT_MIN_GAMES",
    "MEASURED_BATCH_GAMES_PER_HOUR",
    "MEASURED_TABLE_SEATS",
    "SCHEMA_PAIRED_JOB",
    "SCHEMA_READINESS_AUDIT",
    "SERIES_PURPOSES",
    "THROUGHPUT_SOURCE",
    "PairedSeriesJob",
    "PairedSeriesManager",
    "estimate_series_duration",
    "measure_local_paired_throughput",
    "paired_series_manager",
    "planned_detectable_difference_pp",
    "planned_with_cost_table",
    "rotation_plan",
    "simulator_readiness_audit",
    "table_plan",
    "validate_series_id",
]
