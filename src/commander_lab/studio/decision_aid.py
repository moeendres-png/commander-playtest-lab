"""What a finished paired series says for a deck decision (#2491): chance, regret, exclusions.

The verdict of a series answers one question at a fixed error rate. A deck builder also has to act
on an undecided series. This module reads the stored pairs and states, for swapping A for B:

* the chance that B is better, and the **expected loss** of either choice: how many percentage
  points of win rate one gives up on average by adopting B although A is better, and the reverse;
* which differences the 95 % interval rules out;
* a reading: a choice is *cheap* when its expected loss is at most ``TOLERANCE_PP``.

Model, always shown with the figures: the mean difference is normal around the true one with the
seed-cluster standard error (as the interval of the series), and before the series a true
difference is ``N(0, PRIOR_SD_PP)``: most swaps move the win rate by a few points. The prior pulls
large results of small series towards 0; it is an assumption, not a measurement.

This is a ``SIMULATED_RESULT``: these pilots, this table, this engine. It is no verdict, it never
changes the status, maturity or Holm step of a series, and it enters neither the tier list nor a
rating. What cannot be computed is ``None`` with a reason, never 0.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from statistics import NormalDist

from commander_lab.engine.rules.full_game_comparison import cluster_difference_stats

SCHEMA = "studio-decision-aid-1"
PRIOR_SD_PP = 5.0
TOLERANCE_PP = 0.5
#: Below this many seeds the spread between the seeds is itself unknown.
MIN_SEEDS = 10
CENSORING_STOPS = ("CENSORING_LIMIT", "ASYMMETRIC_CENSORING")
MODEL_TEXT = (
    "Modell: Normalverteilung mit dem Seed-Cluster-Standardfehler der Serie; Annahme vor der "
    "Serie: wahre Differenz um 0 mit Streuung 5 pp. Gilt für diese Piloten, diesen Tisch und "
    "diese Engine-Version."
)
READINGS = {
    "either": "Beides ist vertretbar: Der mittlere Verlust liegt jeweils bei höchstens 0,5 pp.",
    "adopt": "Übernehmen ist vertretbar: Der mittlere Verlust liegt bei höchstens 0,5 pp.",
    "keep": "Behalten ist vertretbar: Der mittlere Verlust liegt bei höchstens 0,5 pp.",
    "open": "Die Daten reichen noch nicht: Der mittlere Verlust liegt bei beiden über 0,5 pp.",
}


def _unknown(reason: str) -> dict[str, object]:
    return {
        "schema": SCHEMA,
        "data_class": "SIMULATED_RESULT",
        "available": False,
        "reason": reason,
        "reading": None,
        "reading_text": None,
        "chance_variant_better": None,
        "expected_loss_adopt_pp": None,
        "expected_loss_keep_pp": None,
    }


def _pairs(result: Mapping[str, object]) -> list[tuple[int, float]] | None:
    raw = result.get("pairs")
    if not isinstance(raw, list):
        return None
    pairs: list[tuple[int, float]] = []
    for row in raw:
        seed = row.get("seed") if isinstance(row, Mapping) else None
        difference = row.get("difference") if isinstance(row, Mapping) else None
        if (
            type(seed) is not int
            or isinstance(difference, bool)
            or not isinstance(difference, int | float)
            or not math.isfinite(difference)
            or not (-1.0 <= difference <= 1.0)
        ):
            return None  # one unreadable pair makes the whole figure unknown
        pairs.append((seed, float(difference)))
    return pairs


def decision_aid(
    result: Mapping[str, object] | None, *, purpose: object = None
) -> dict[str, object]:
    """The decision aid of one finished series result (pure; reads the stored pairs)."""
    if result is None:
        return _unknown("kein Ergebnis")
    if purpose == "control":
        return _unknown("Kontrollserie: sie prüft das Verfahren, keine Deckentscheidung")
    if result.get("stop_reason") in CENSORING_STOPS:
        return _unknown("Zensierung: zu viele oder einseitig fehlende Paare")
    pairs = _pairs(result)
    if not pairs:
        return _unknown("keine auswertbaren Paare")
    seeds = len({seed for seed, _ in pairs})
    if seeds < MIN_SEEDS:
        return _unknown(f"nur {seeds} Seeds, nötig sind {MIN_SEEDS}")
    interval, _, error = cluster_difference_stats(pairs)
    if (
        interval is None
        or error is None
        or not math.isfinite(error)
        or error <= 0.0
        or error >= 1e150
    ):
        return _unknown("keine Streuung zwischen den Seeds: Unsicherheit unbekannt")
    mean = 100.0 * sum(difference for _, difference in pairs) / len(pairs)
    variance = (100.0 * error) ** 2
    shrink = PRIOR_SD_PP**2 / (PRIOR_SD_PP**2 + variance)
    expected = shrink * mean
    spread = math.sqrt(shrink * variance)
    if not (math.isfinite(variance) and math.isfinite(spread)) or spread <= 0.0:
        return _unknown("keine Streuung zwischen den Seeds: Unsicherheit unbekannt")
    normal = NormalDist()
    ratio = expected / spread
    # E[max(d, 0)] and E[max(-d, 0)] of d ~ N(expected, spread)
    gain = max(0.0, expected * normal.cdf(ratio) + spread * normal.pdf(ratio))
    loss = max(0.0, -expected * normal.cdf(-ratio) + spread * normal.pdf(ratio))
    gain, loss = (
        round(gain, 2) + 0.0,
        round(loss, 2) + 0.0,
    )  # the reading follows the figures as shown
    adopt_cheap, keep_cheap = loss <= TOLERANCE_PP, gain <= TOLERANCE_PP
    if adopt_cheap and keep_cheap:
        reading = "either"
    elif adopt_cheap:
        reading = "adopt"
    elif keep_cheap:
        reading = "keep"
    else:
        reading = "open"
    return {
        "schema": SCHEMA,
        "data_class": "SIMULATED_RESULT",
        "available": True,
        "reason": None,
        "reading": reading,
        "reading_text": READINGS[reading],
        "chance_variant_better": round(normal.cdf(ratio), 4) + 0.0,
        "expected_loss_adopt_pp": loss,
        "expected_loss_keep_pp": gain,
        "observed_difference_pp": round(mean, 2) + 0.0,
        "expected_difference_pp": round(expected, 2) + 0.0,
        "ruled_out_above_pp": round(100.0 * interval.high, 2) + 0.0,
        "ruled_out_below_pp": round(100.0 * interval.low, 2) + 0.0,
        "pairs": len(pairs),
        "seeds": seeds,
        "tolerance_pp": TOLERANCE_PP,
        "prior_sd_pp": PRIOR_SD_PP,
        "model_text": MODEL_TEXT,
    }
