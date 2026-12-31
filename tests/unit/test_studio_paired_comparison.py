"""Paired deck comparison on Studio logs (#1267): pairing, stop rule, censoring.

All data is synthetic. The scripted player writes a real Studio game log per game
and reads its exposure back from the log, exactly as the recorded-game player
does, so the tests cover the whole log path without an engine.
"""

from __future__ import annotations

import ast
import hashlib
import json
import math
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.engine.rules.full_game_comparison import cluster_difference_stats
from commander_lab.engine.rules.project import load_rules_deck_snapshot
from commander_lab.qualification.current_boundary.bridge_launcher import (
    canonical_xmage_engine_pin,
)
from commander_lab.studio import __main__ as studio_cli
from commander_lab.studio import paired_comparison
from commander_lab.studio.card_outcomes import game_exposures, load_exposures
from commander_lab.studio.paired_comparison import (
    DEFAULT_SIGNIFICANCE_LEVEL,
    DEFAULT_THRESHOLD_PP,
    PlayedGame,
    _summarize,
    pair_exposures,
    run_comparison_series,
)


def _pair_logs(
    games_dir: Path,
    *,
    base_deck_id: str,
    variant_deck_id: str,
    allow_mixed: bool = False,
) -> tuple[dict[str, object], dict[str, object]]:
    """Exercise the live exposure loader, pairer, and summarizer directly in tests."""
    report = load_exposures(games_dir)
    pairs, unpaired_base, unpaired_variant, seedless = pair_exposures(
        report["exposures"], base_deck_id=base_deck_id, variant_deck_id=variant_deck_id
    )
    result, _ = _summarize(
        pairs,
        base_deck_id=base_deck_id,
        variant_deck_id=variant_deck_id,
        threshold_pp=DEFAULT_THRESHOLD_PP,
        significance_level=DEFAULT_SIGNIFICANCE_LEVEL,
        alpha=DEFAULT_SIGNIFICANCE_LEVEL,
        exposures=report["exposures"],
        allow_mixed=allow_mixed,
        series=False,
    )
    if seedless:
        result["warnings"].append(
            f"{seedless} game(s) of the two decks carry no seed and cannot pair"
        )
    result["unpaired_base"] = unpaired_base
    result["unpaired_variant"] = unpaired_variant
    return result, report


pytestmark = pytest.mark.usefixtures("fixed_bridge_jar_for_the_experiment_start_gate")

COMMIT = "a" * 40
BASE = "deck/base"
VARIANT = "deck/variant"
OPP1 = "deck/opp1"
OPP2 = "deck/opp2"
OPPONENTS = (OPP1, OPP2)


def _write_log(
    folder: Path,
    game_id: str,
    *,
    decks: list[str],
    winners: list[int],
    seed: int | None,
    commit: str = COMMIT,
    status: str | None = "finished",
) -> Path:
    header: dict[str, object] = {
        "kind": "header",
        "schema": "studio-game-log-1",
        "game_id": game_id,
        "seed": seed,
        "engine_commit": commit,
        "pilot": "Pilot 1.0.0",
        "decision_policy": "policy-1",
        "seats": [
            {"seat": seat, "deck_id": deck, "commanders": [f"Cmd {seat}"]}
            for seat, deck in enumerate(decks)
        ],
    }
    lines: list[dict[str, object]] = [header]
    if status is not None:
        lines.append({"kind": "result", "status": status, "winner_seats": winners})
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{game_id}.jsonl"
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return path


def _write_deck(path: Path, deck_id: str, cards: list[str]) -> None:
    rows = [{"oracle_name": "Boss", "quantity": 1, "zone": "commander"}]
    rows += [{"oracle_name": card, "quantity": 1, "zone": "main"} for card in cards]
    rows.append({"oracle_name": "Zzz Forest", "quantity": 99 - len(cards), "zone": "main"})
    deck = {
        "deck_id": deck_id,
        "name": deck_id,
        "commander": {"commanders": ["Boss"]},
        "cards": rows,
    }
    path.write_text(json.dumps(deck), encoding="utf-8")


def _table(arm: str, seat: int) -> list[str]:
    """Seat-ordered decks of one comparison game: the contender in ``seat``."""
    order = [BASE if arm == "base" else VARIANT, OPP1, OPP2]
    return [order[(index - seat) % 3] for index in range(3)]


class _ScriptedPlayer:
    """A PairPlayer: ``winner(arm, seed, seat)`` names the winning seat of a game."""

    def __init__(
        self,
        folder: Path,
        winner: Callable[[str, int, int], int],
        fail: Callable[[str, int, int], str | None] | None = None,
    ) -> None:
        self.folder = folder
        self.winner = winner
        self.fail = fail or (lambda arm, seed, seat: None)
        self.calls: list[tuple[str, int, int]] = []

    def __call__(self, arm: str, seed: int, seat: int) -> PlayedGame:
        self.calls.append((arm, seed, seat))
        failure = self.fail(arm, seed, seat)
        if failure is not None:
            return {"exposure": None, "failure_class": failure}
        path = _write_log(
            self.folder,
            f"{arm}-s{seed}-t{seat}",
            decks=_table(arm, seat),
            winners=[self.winner(arm, seed, seat)],
            seed=seed,
        )
        return {"exposure": game_exposures(path), "failure_class": None}


def _variant_sweeps(arm: str, seed: int, seat: int) -> int:
    """The variant wins every game, the base loses every game."""
    return seat if arm == "variant" else (seat + 1) % 3


# --- pairing over logs -------------------------------------------------------------------


def test_pairing_needs_same_seed_seat_and_table(tmp_path: Path) -> None:
    _write_log(tmp_path, "b7", decks=[BASE, OPP1, OPP2], winners=[0], seed=7)
    _write_log(tmp_path, "v7", decks=[VARIANT, OPP1, OPP2], winners=[1], seed=7)
    _write_log(tmp_path, "v8", decks=[VARIANT, OPP1, OPP2], winners=[0], seed=8)
    _write_log(tmp_path, "b9", decks=[BASE, OPP1, "deck/opp3"], winners=[0], seed=9)
    _write_log(tmp_path, "v9", decks=[VARIANT, OPP1, OPP2], winners=[0], seed=9)
    result, _ = _pair_logs(tmp_path, base_deck_id=BASE, variant_deck_id=VARIANT)
    assert result["pairs_completed"] == 1
    pair = result["pairs"][0]
    assert (pair["seed"], pair["seat"]) == (7, 0)
    assert pair["base_credit"] == 1.0 and pair["variant_credit"] == 0.0
    assert result["difference_pp"] == -100.0
    # seed 8 has no base game; seed 9 sits at different tables: nothing pairs silently
    assert result["unpaired_base"] == 1 and result["unpaired_variant"] == 2


def test_duplicate_keys_pair_off_in_game_id_order(tmp_path: Path) -> None:
    _write_log(tmp_path, "b2", decks=[BASE, OPP1, OPP2], winners=[0], seed=5)
    _write_log(tmp_path, "b1", decks=[BASE, OPP1, OPP2], winners=[1], seed=5)
    _write_log(tmp_path, "v1", decks=[VARIANT, OPP1, OPP2], winners=[0], seed=5)
    result, _ = _pair_logs(tmp_path, base_deck_id=BASE, variant_deck_id=VARIANT)
    assert result["pairs_completed"] == 1
    assert result["pairs"][0]["base_game_id"] == "b1"
    assert result["unpaired_base"] == 1


def test_no_pairs_is_reported_not_scored(tmp_path: Path) -> None:
    _write_log(tmp_path, "b1", decks=[BASE, OPP1, OPP2], winners=[0], seed=1)
    result, _ = _pair_logs(tmp_path, base_deck_id=BASE, variant_deck_id=VARIANT)
    assert result["status"] == "NO_PAIRS" and result["stop_reason"] == "NO_PAIRS"
    assert result["difference_pp"] is None and result["sign_test_p_value"] is None
    assert result["discordant_share"] is None
    assert result["discordant_share_if_independent"] is None
    assert result["unpaired_base"] == 1


def test_paired_statistics_match_hand_computed_values(tmp_path: Path) -> None:
    # 10 pairs at seat 0: the variant wins 7, the base wins 3, no ties.
    for seed in range(1, 11):
        variant_won = seed <= 7
        _write_log(
            tmp_path,
            f"b{seed}",
            decks=[BASE, OPP1, OPP2],
            winners=[1] if variant_won else [0],
            seed=seed,
        )
        _write_log(
            tmp_path,
            f"v{seed}",
            decks=[VARIANT, OPP1, OPP2],
            winners=[0] if variant_won else [1],
            seed=seed,
        )
    result, _ = _pair_logs(tmp_path, base_deck_id=BASE, variant_deck_id=VARIANT)
    assert result["pairs_completed"] == 10
    assert result["base_rate"] == 0.3 and result["variant_rate"] == 0.7
    assert result["difference_pp"] == 40.0
    assert result["variant_only_wins"] == 7 and result["baseline_only_wins"] == 3
    assert result["tied_pairs"] == 0
    # all 10 pairs discordant; independent games at 30 % / 70 % would give 0.3*0.3+0.7*0.7
    assert result["discordant_share"] == 1.0
    assert result["discordant_share_if_independent"] == pytest.approx(0.58)
    # exact sign test: 2 * (1 + 10 + 45 + 120) / 1024
    assert result["sign_test_p_value"] == 0.34375
    ci = result["difference_ci95_pp"]
    assert ci is not None and ci[0] < 0.0 < ci[1]
    assert result["detectable_difference_pp"] is not None
    assert result["status"] == "NOT_DECIDED" and result["stop_reason"] == "SINGLE_LOOK"
    assert result["pods"] == [{"opponents": [OPP1, OPP2], "pairs": 10}]


def test_discordant_share_counts_tied_pairs_in_the_denominator(tmp_path: Path) -> None:
    # 10 pairs: variant only 3, base only 1, both win 1, both lose 5 -> rates 0.2 / 0.4
    outcomes = {1: (0, 1), 2: (0, 1), 3: (0, 1), 4: (1, 0), 5: (1, 1)}
    for seed in range(1, 11):
        base_won, variant_won = outcomes.get(seed, (0, 0))
        _write_log(
            tmp_path,
            f"b{seed}",
            decks=[BASE, OPP1, OPP2],
            winners=[0] if base_won else [1],
            seed=seed,
        )
        _write_log(
            tmp_path,
            f"v{seed}",
            decks=[VARIANT, OPP1, OPP2],
            winners=[0] if variant_won else [1],
            seed=seed,
        )
    result, _ = _pair_logs(tmp_path, base_deck_id=BASE, variant_deck_id=VARIANT)
    assert result["base_rate"] == 0.2 and result["variant_rate"] == 0.4
    assert result["tied_pairs"] == 6
    # 4 discordant of 10 pairs (not of the 4 discordant ones)
    assert result["discordant_share"] == 0.4
    # independent games: 0.2 * 0.6 + 0.4 * 0.8 = 0.44 (not 0.2**2 + 0.4**2 = 0.2)
    assert result["discordant_share_if_independent"] == pytest.approx(0.44)


def test_mixed_engine_commits_are_refused_unless_allowed(tmp_path: Path) -> None:
    _write_log(tmp_path, "b1", decks=[BASE, OPP1, OPP2], winners=[0], seed=1)
    _write_log(tmp_path, "v1", decks=[VARIANT, OPP1, OPP2], winners=[0], seed=1, commit="b" * 40)
    with pytest.raises(ValueError, match="mixed engine commits"):
        _pair_logs(tmp_path, base_deck_id=BASE, variant_deck_id=VARIANT)
    pooled, _ = _pair_logs(tmp_path, base_deck_id=BASE, variant_deck_id=VARIANT, allow_mixed=True)
    assert len(pooled["engine_commits"]) == 2
    assert any("mixed engine commits" in w for w in pooled["warnings"])


def test_pairs_of_two_table_sizes_are_never_averaged_unless_allowed(tmp_path: Path) -> None:
    """#1694: each pair has one table size, but pairs of 2 and 3 seats in one folder have other
    base win rates; their differences are not averaged into one answer unless allowed."""
    _write_log(tmp_path, "b1", decks=[BASE, OPP1, OPP2], winners=[0], seed=1)
    _write_log(tmp_path, "v1", decks=[VARIANT, OPP1, OPP2], winners=[1], seed=1)
    _write_log(tmp_path, "b2", decks=[BASE, OPP1], winners=[1], seed=2)
    _write_log(tmp_path, "v2", decks=[VARIANT, OPP1], winners=[0], seed=2)
    with pytest.raises(ValueError, match="mixed table sizes in one comparison: 2, 3"):
        _pair_logs(tmp_path, base_deck_id=BASE, variant_deck_id=VARIANT)
    pooled, _ = _pair_logs(tmp_path, base_deck_id=BASE, variant_deck_id=VARIANT, allow_mixed=True)
    assert pooled["pairs_completed"] == 2
    assert "mixed table sizes pooled: 2, 3" in pooled["warnings"]
    # one table size only: no refusal, no warning
    (tmp_path / "b2.jsonl").unlink()
    (tmp_path / "v2.jsonl").unlink()
    single, _ = _pair_logs(tmp_path, base_deck_id=BASE, variant_deck_id=VARIANT)
    assert single["pairs_completed"] == 1
    assert not any("table sizes" in w for w in single["warnings"])


# --- the series that stops by itself -----------------------------------------------------


def test_clear_sweep_stops_at_the_second_look(tmp_path: Path) -> None:
    player = _ScriptedPlayer(tmp_path, _variant_sweeps)
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 41)),
        tested_seats=[0],
        budget_pairs=40,
        look_every_pairs=10,
        play=player,
        execution={"series_id": "test-sweep"},
    )
    # The first look (10 pairs, O'Brien-Fleming level ~0.0001) cannot decide even a
    # sweep (sign test 2/2**10 = 0.002); the second look (20 pairs, level ~0.0055)
    # decides it. The remaining 20 pairs are never played.
    assert result["status"] == "DECIDED" and result["answer"] == "ABOVE"
    assert result["stop_reason"] == "DECIDED_ABOVE"
    assert result["looks_used"] == 2 and result["looks_planned"] == 4
    assert result["pairs_played"] == 20 and result["pairs_completed"] == 20
    assert len(player.calls) == 40
    assert result["difference_pp"] == 100.0
    assert result["seeds"] == list(range(1, 21))


def test_even_series_runs_to_the_budget_and_reports_not_decided(tmp_path: Path) -> None:
    def winner(arm: str, seed: int, seat: int) -> int:
        variant_won = seed % 2 == 0
        return seat if (arm == "variant") == variant_won else (seat + 1) % 3

    player = _ScriptedPlayer(tmp_path, winner)
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 21)),
        tested_seats=[0],
        budget_pairs=20,
        look_every_pairs=10,
        play=player,
    )
    assert result["status"] == "NOT_DECIDED"
    assert result["stop_reason"] == "BUDGET_EXHAUSTED"
    assert result["pairs_played"] == 20 and result["pairs_completed"] == 20
    assert result["difference_pp"] == 0.0
    assert len(player.calls) == 40


def test_failed_game_censors_its_pair_and_is_never_a_loss(tmp_path: Path) -> None:
    player = _ScriptedPlayer(
        tmp_path,
        _variant_sweeps,
        fail=lambda arm, seed, seat: "EngineError" if (arm, seed) == ("variant", 3) else None,
    )
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 11)),
        tested_seats=[0],
        budget_pairs=10,
        look_every_pairs=5,
        max_censored_share=0.2,
        play=player,
    )
    assert result["pairs_completed"] == 9 and result["pairs_censored"] == 1
    assert result["games_failed_variant"] == 1 and result["games_failed_base"] == 0
    assert result["failure_classes"]["variant"] == {"EngineError": 1}
    # the finished base game of seed 3 is in no pair: it scores nowhere
    assert all(pair["seed"] != 3 for pair in result["pairs"])
    assert result["base_rate"] == 0.0 and result["variant_rate"] == 1.0
    assert result["status"] == "DECIDED" and result["pairs_played"] == 10


def _thirty_wins_ten_ties(arm: str, seed: int, seat: int) -> int:
    """Difference +1 on seeds 1..30, a tie (both lose) on seeds 31..40."""
    if seed <= 30:
        return seat if arm == "variant" else (seat + 1) % 3
    return (seat + 1) % 3


def test_threshold_above_is_decided(tmp_path: Path) -> None:
    player = _ScriptedPlayer(tmp_path, _thirty_wins_ten_ties)
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 41)),
        tested_seats=[0],
        budget_pairs=40,
        look_every_pairs=40,
        threshold_pp=55.0,
        play=player,
    )
    # mean difference 75 pp, interval about [61, 89]: entirely above 55
    assert result["difference_pp"] == 75.0
    assert result["status"] == "DECIDED" and result["answer"] == "ABOVE"


def test_threshold_not_above_is_decided(tmp_path: Path) -> None:
    player = _ScriptedPlayer(tmp_path, _thirty_wins_ten_ties)
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 41)),
        tested_seats=[0],
        budget_pairs=40,
        look_every_pairs=40,
        threshold_pp=95.0,
        play=player,
    )
    # the same interval [61, 89] lies entirely at or below 95: not greater
    assert result["status"] == "DECIDED" and result["answer"] == "NOT_ABOVE"
    assert result["stop_reason"] == "DECIDED_NOT_ABOVE"


def test_seat_rotation_pairs_every_seat(tmp_path: Path) -> None:
    def winner(arm: str, seed: int, seat: int) -> int:
        variant_won = seed == 1
        return seat if (arm == "variant") == variant_won else (seat + 1) % 3

    player = _ScriptedPlayer(tmp_path, winner)
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=[1, 2],
        tested_seats=[0, 1, 2],
        budget_pairs=6,
        look_every_pairs=6,
        play=player,
        execution={"series_id": "test-rotation", "rotate_seats": True},
    )
    assert {seat for _, _, seat in player.calls} == {0, 1, 2}
    assert result["pairs_completed"] == 6
    assert result["tested_seats"] == [0, 1, 2]
    assert all(pair["seat"] in (0, 1, 2) for pair in result["pairs"])
    assert result["status"] == "NOT_DECIDED"


def test_result_names_provenance_and_execution(tmp_path: Path) -> None:
    player = _ScriptedPlayer(tmp_path, _variant_sweeps)
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 41)),
        tested_seats=[0],
        budget_pairs=40,
        look_every_pairs=10,
        play=player,
        execution={"series_id": "test-prov"},
    )
    assert result["data_class"] == "SIMULATED_RESULT"
    assert result["engine_pin"] == canonical_xmage_engine_pin()
    assert result["engine_commits"] == [COMMIT]
    assert result["pilots"] == ["Pilot 1.0.0"]
    assert result["decision_policies"] == ["policy-1"]
    assert result["pods"] == [{"opponents": [OPP1, OPP2], "pairs": 20}]
    assert result["execution"]["mode"] == "series"
    assert result["execution"]["series_id"] == "test-prov"
    assert "cluster_difference_stats" in result["question"]["method"]
    text = paired_comparison.format_comparison(result)
    assert "DECIDED_ABOVE" in text and "pairs 20" in text


# --- regression tests from the #1296 review ----------------------------------------------


def test_seedless_games_warn_and_never_pair(tmp_path: Path) -> None:
    _write_log(tmp_path, "b7", decks=[BASE, OPP1, OPP2], winners=[0], seed=7)
    _write_log(tmp_path, "v7", decks=[VARIANT, OPP1, OPP2], winners=[0], seed=7)
    _write_log(tmp_path, "b-noseed", decks=[BASE, OPP1, OPP2], winners=[0], seed=None)
    result, _ = _pair_logs(tmp_path, base_deck_id=BASE, variant_deck_id=VARIANT)
    assert result["pairs_completed"] == 1
    assert any("carry no seed" in w for w in result["warnings"])


def test_zero_spread_rotation_counts_seeds_not_pairs(tmp_path: Path) -> None:
    player = _ScriptedPlayer(tmp_path, _variant_sweeps)
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=[1, 2, 3, 4, 5],
        tested_seats=[0, 1, 2],
        budget_pairs=15,
        look_every_pairs=5,
        play=player,
    )
    # Every pair difference is +1 (zero spread), so the sign test over the
    # seeds is the only evidence: at the second look the pairs come from only
    # 4 seeds (2/2**4 = 0.125, above the look level ~0.0157), and even all 5
    # seeds (2/2**5 = 0.0625) stay above the last level (~0.0336). Counting
    # pairs instead would decide at the second look (2/2**10 = 0.002) on
    # fewer independent shuffles than the count claims.
    assert result["status"] == "NOT_DECIDED"
    assert result["stop_reason"] == "BUDGET_EXHAUSTED"
    assert result["pairs_played"] == 15 and result["pairs_completed"] == 15
    assert result["difference_pp"] == 100.0
    assert len(player.calls) == 30


def test_zero_spread_sweep_decides_at_the_full_budget_on_seeds(tmp_path: Path) -> None:
    player = _ScriptedPlayer(tmp_path, _variant_sweeps)
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 9)),
        tested_seats=[0, 1],
        budget_pairs=16,
        look_every_pairs=4,
        play=player,
    )
    # 8 seeds x 2 seats, every difference +1. The seed sign test reaches
    # 2/2**8 = 0.0078 only at the last look (level ~0.0264); at the third
    # look 6 seeds give 2/2**6 = 0.03125 > ~0.0181, so nothing may decide
    # before the full budget. Counting pairs would decide at the third look
    # (2/2**12 = 0.0005): the stop look proves the seeds are the unit, and
    # the sweep still decides once enough seeds lean one way.
    assert result["status"] == "DECIDED" and result["answer"] == "ABOVE"
    assert result["looks_used"] == 4 and result["looks_planned"] == 4
    assert result["pairs_played"] == 16 and result["pairs_completed"] == 16


def test_misseated_game_censors_its_pair(tmp_path: Path) -> None:
    def play(arm: str, seed: int, seat: int) -> PlayedGame:
        if arm == "variant" and seed == 2:
            # the game finished, but the variant sits at seat 1, not the tested seat
            path = _write_log(
                tmp_path, "v2-misseated", decks=[OPP1, VARIANT, OPP2], winners=[1], seed=seed
            )
        else:
            path = _write_log(
                tmp_path,
                f"{arm}-s{seed}-t{seat}",
                decks=_table(arm, seat),
                winners=[seat],
                seed=seed,
            )
        return {"exposure": game_exposures(path), "failure_class": None}

    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=[1, 2],
        tested_seats=[0],
        budget_pairs=2,
        look_every_pairs=2,
        play=play,
    )
    assert result["pairs_completed"] == 1 and result["pairs_censored"] == 1
    assert result["games_failed_variant"] == 1 and result["games_failed_base"] == 0
    assert result["failure_classes"]["variant"] == {"Misseated": 1}
    assert any("did not seat" in w for w in result["warnings"])


def test_series_mixed_engine_commits_are_refused(tmp_path: Path) -> None:
    def play(arm: str, seed: int, seat: int) -> PlayedGame:
        path = _write_log(
            tmp_path,
            f"{arm}-s{seed}-t{seat}",
            decks=_table(arm, seat),
            winners=[seat],
            seed=seed,
            commit=COMMIT if arm == "base" else "b" * 40,
        )
        return {"exposure": game_exposures(path), "failure_class": None}

    with pytest.raises(ValueError, match="mixed engine commits"):
        run_comparison_series(
            base_deck_id=BASE,
            variant_deck_id=VARIANT,
            seeds=[1, 2],
            tested_seats=[0],
            budget_pairs=2,
            look_every_pairs=2,
            play=play,
        )


def test_series_configuration_is_refused_before_any_game() -> None:
    def forbidden(arm: str, seed: int, seat: int) -> PlayedGame:
        raise AssertionError("no game may be played for an invalid configuration")

    with pytest.raises(ValueError, match="different decks"):
        run_comparison_series(
            base_deck_id=BASE,
            variant_deck_id=BASE,
            seeds=[1, 2],
            tested_seats=[0],
            budget_pairs=2,
            look_every_pairs=1,
            play=forbidden,
        )
    with pytest.raises(ValueError, match="planned units"):
        run_comparison_series(
            base_deck_id=BASE,
            variant_deck_id=VARIANT,
            seeds=[1, 2],
            tested_seats=[0],
            budget_pairs=3,
            look_every_pairs=1,
            play=forbidden,
        )
    with pytest.raises(ValueError, match="at least"):
        run_comparison_series(
            base_deck_id=BASE,
            variant_deck_id=VARIANT,
            seeds=[1, 2],
            tested_seats=[0],
            budget_pairs=1,
            look_every_pairs=1,
            play=forbidden,
        )


# --- regression tests from the #1309 review ----------------------------------------------


def test_censoring_above_threshold_stays_not_decided_with_reason(tmp_path: Path) -> None:
    player = _ScriptedPlayer(
        tmp_path,
        _variant_sweeps,
        fail=lambda arm, seed, seat: "EngineError" if (arm, seed) == ("variant", 3) else None,
    )
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 11)),
        tested_seats=[0],
        budget_pairs=10,
        look_every_pairs=5,
        play=player,
    )
    assert result["pairs_completed"] == 9 and result["pairs_censored"] == 1
    assert result["status"] == "NOT_DECIDED"
    assert result["answer"] is None
    assert result["stop_reason"] == "CENSORING_LIMIT"
    assert any("max_censored_share" in w for w in result["warnings"])


def test_asymmetric_censoring_blocks_decision_even_below_share_limit(tmp_path: Path) -> None:
    # 3 failures in 80 pairs = 3.75% (below 5%), yet all 3 strike the variant arm (p = 0.25).
    player = _ScriptedPlayer(
        tmp_path,
        _variant_sweeps,
        fail=lambda arm, seed, seat: (
            "EngineError" if arm == "variant" and seed in (1, 2, 3) else None
        ),
    )
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 81)),
        tested_seats=[0],
        budget_pairs=80,
        look_every_pairs=40,
        play=player,
    )
    assert result["pairs_censored"] == 3
    assert result["games_failed_base"] == 0 and result["games_failed_variant"] == 3
    assert result["status"] == "NOT_DECIDED"
    assert result["answer"] is None
    assert result["stop_reason"] == "ASYMMETRIC_CENSORING"
    assert any("one-sided censoring" in w for w in result["warnings"])


def test_minor_balanced_censoring_within_limit_still_decides(tmp_path: Path) -> None:
    # 1 censored pair in 40 (2.5% <= 5%, p = 1.0) is within the censoring guard.
    player = _ScriptedPlayer(
        tmp_path,
        _variant_sweeps,
        fail=lambda arm, seed, seat: "EngineError" if (arm, seed) == ("variant", 5) else None,
    )
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 41)),
        tested_seats=[0],
        budget_pairs=40,
        look_every_pairs=40,
        play=player,
    )
    assert result["pairs_censored"] == 1
    assert result["status"] == "DECIDED" and result["answer"] == "ABOVE"


def test_decision_ci_uses_look_alpha_and_formats_distinct_label(tmp_path: Path) -> None:
    player = _ScriptedPlayer(tmp_path, _thirty_wins_ten_ties)
    # 95% CI is ~[60.98, 89.02] (contains 62.0); at significance_level=0.10 the 90%
    # decision CI is ~[63.32, 86.68] (strictly above 62.0), so the result decides ABOVE.
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 41)),
        tested_seats=[0],
        budget_pairs=40,
        look_every_pairs=40,
        threshold_pp=62.0,
        significance_level=0.10,
        play=player,
    )
    assert result["status"] == "DECIDED" and result["answer"] == "ABOVE"
    assert result["decision_alpha"] == 0.1
    assert result["decision_level_pct"] == 90.0
    ci95 = result["difference_ci95_pp"]
    dci = result["decision_ci_pp"]
    assert ci95 is not None and dci is not None
    assert ci95[0] < 62.0 < dci[0]
    text = paired_comparison.format_comparison(result)
    assert "95% CI" in text
    assert "90% decision CI (alpha 0.1)" in text


def test_series_stops_on_first_mixed_game_before_playing_more(tmp_path: Path) -> None:
    calls: list[tuple[str, int, int]] = []

    def play(arm: str, seed: int, seat: int) -> PlayedGame:
        calls.append((arm, seed, seat))
        commit = COMMIT if arm == "base" else "b" * 40
        path = _write_log(
            tmp_path,
            f"{arm}-s{seed}-t{seat}",
            decks=_table(arm, seat),
            winners=[seat],
            seed=seed,
            commit=commit,
        )
        return {"exposure": game_exposures(path), "failure_class": None}

    with pytest.raises(ValueError, match="mixed engine commits"):
        run_comparison_series(
            base_deck_id=BASE,
            variant_deck_id=VARIANT,
            seeds=list(range(1, 21)),
            tested_seats=[0],
            budget_pairs=20,
            look_every_pairs=10,
            play=play,
        )
    # Stopped right after pair 1 variant; never played pairs 2..20.
    assert len(calls) == 2


def test_compare_decks_cli_validates_bounds_and_seats_before_loading_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = [str(tmp_path / f"missing-{i}.json") for i in range(10)]
    # Too many opponents (8 -> 9 seats > 8 max, #1672) fails before reading any file.
    args_too_many_opponents = [
        "compare-decks",
        "--base-deck",
        missing[0],
        "--variant-deck",
        missing[1],
        *[item for path in missing[2:] for item in ("--opponent", path)],
    ]
    assert studio_cli.main(args_too_many_opponents) == 2
    assert "1 to 7 opponents" in capsys.readouterr().err

    # Out-of-bounds --pairs fails before reading any file.
    for bad_pairs in ("1", "1001"):
        code = studio_cli.main(
            [
                "compare-decks",
                "--base-deck",
                missing[0],
                "--variant-deck",
                missing[1],
                "--opponent",
                missing[2],
                "--pairs",
                bad_pairs,
            ]
        )
        assert code == 2
        assert "pairs must be between" in capsys.readouterr().err

    # --seat 4 on a 4-seat table (3 opponents) must be rejected (formerly len(decks)==5 allowed it).
    code = studio_cli.main(
        [
            "compare-decks",
            "--base-deck",
            missing[0],
            "--variant-deck",
            missing[1],
            "--opponent",
            missing[2],
            "--opponent",
            missing[3],
            "--opponent",
            missing[4],
            "--seat",
            "4",
        ]
    )
    assert code == 2
    assert "0..3" in capsys.readouterr().err

    # --rotate-seats rotates only across table_size = 1 + len(opponents), not len(decks).
    seen_tested_seats: list[int] = []
    execution: list[dict[str, object]] = []
    for name, cards in {
        "base": ["Alpha", "Beta", "Gamma"],
        # a swap that crosses the alphabet: Aaa replaces Gamma, so by name every card moves a slot
        "var": ["Aaa", "Alpha", "Beta"],
        "o1": ["Alpha"],
        "o2": ["Alpha"],
        "o3": ["Alpha"],
    }.items():
        _write_deck(tmp_path / f"{name}.json", name, cards)
    variant_file = (tmp_path / "var.json").read_bytes()
    played: list[dict[str, Path]] = []

    def fake_player(*args: object, **kwargs: object) -> object:
        played.append(dict(kwargs["paths_by_deck_id"]))  # type: ignore[call-overload]
        return lambda arm, seed, seat: {"exposure": None, "failure_class": None}

    monkeypatch.setattr(paired_comparison, "recorded_game_player", fake_player)

    def fake_run(**kwargs: object) -> dict[str, object]:
        seen_tested_seats.extend(list(kwargs["tested_seats"]))  # type: ignore[call-overload]
        execution.append(dict(kwargs["execution"]))  # type: ignore[call-overload]
        return {
            "base_deck_id": BASE,
            "variant_deck_id": VARIANT,
            "data_class": "SIMULATED_RESULT",
            "status": "NO_PAIRS",
            "answer": None,
            "stop_reason": "NO_PAIRS",
            "question": {"threshold_pp": 0.0, "significance_level": 0.05, "method": "m"},
            "pairs_completed": 0,
            "pairs_censored": 0,
            "unpaired_base": 0,
            "unpaired_variant": 0,
            "games_failed_base": 0,
            "games_failed_variant": 0,
            "looks_used": 0,
            "looks_planned": 1,
            "difference_pp": None,
            "seeds_completed": [],
            "pods": [],
            "tested_seats": list(kwargs["tested_seats"]),  # type: ignore[call-overload]
            "engine_commits": [],
            "engine_pin": "0" * 40,
            "pilots": [],
            "warnings": [],
        }

    monkeypatch.setattr(paired_comparison, "run_comparison_series", fake_run)
    monkeypatch.setattr(studio_cli, "series_engine", lambda *a, **kw: None)
    rotate_code = studio_cli.main(
        [
            "--data",
            str(tmp_path),
            "compare-decks",
            "--base-deck",
            str(tmp_path / "base.json"),
            "--variant-deck",
            str(tmp_path / "var.json"),
            "--opponent",
            str(tmp_path / "o1.json"),
            "--opponent",
            str(tmp_path / "o2.json"),
            "--opponent",
            str(tmp_path / "o3.json"),
            "--pairs",
            "8",
            "--look-every",
            "4",
            "--rotate-seats",
        ]
    )
    assert rotate_code == 0
    assert seen_tested_seats == [0, 1, 2, 3]
    # The variant is played from a copy with the new card in the slot of the card it replaces;
    # the deck file of the user stays as it was.
    assert load_rules_deck_snapshot(played[0]["base"]).mainboard[:3] == ("Alpha", "Beta", "Gamma")
    assert load_rules_deck_snapshot(played[0]["var"]).mainboard[:3] == ("Alpha", "Beta", "Aaa")
    assert (tmp_path / "var.json").read_bytes() == variant_file
    assert execution[0]["slot_alignment"]["swapped_slots"] == 1  # type: ignore[index]

    # #2492: closing the pool waits for games started ahead; the result is out before that.
    out = tmp_path / "result.json"
    at_close: list[tuple[bool, str]] = []

    class _HangingPool:
        def summary(self) -> None:
            return None

        def close(self) -> None:
            at_close.append((out.exists(), capsys.readouterr().out))
            raise KeyboardInterrupt

    monkeypatch.setattr(
        paired_comparison,
        "recorded_game_player",
        lambda *_a, **_k: paired_comparison.WindowPlayer(
            lambda arm, seed, seat: {"exposure": None, "failure_class": None},
            [_HangingPool()],  # type: ignore[list-item]
        ),
    )
    decks = {name: str(tmp_path / f"{name}.json") for name in ("base", "var", "o1", "o2", "o3")}
    capsys.readouterr()  # drop the output of the runs above
    with pytest.raises(KeyboardInterrupt):
        studio_cli.main(
            [
                *("--data", str(tmp_path / "hang"), "compare-decks"),
                *("--base-deck", decks["base"], "--variant-deck", decks["var"]),
                *("--opponent", decks["o1"], "--opponent", decks["o2"], "--opponent", decks["o3"]),
                *("--pairs", "8", "--out", str(out)),
            ]
        )
    assert len(at_close) == 1 and at_close[0][0] and BASE in at_close[0][1]


def test_arm_index_uses_lowest_seat_when_deck_is_seated_twice(tmp_path: Path) -> None:
    path = _write_log(
        tmp_path,
        "dup-seat",
        decks=[OPP1, BASE, BASE, OPP2],
        winners=[2],
        seed=9,
    )
    exposure = game_exposures(path)
    assert exposure is not None
    # Seat 2 won (win_credit=1.0) while lowest seat 1 lost (win_credit=0.0): seat 1 governs.
    index, seedless, conflicted = paired_comparison._arm_index([exposure], BASE)
    assert seedless == 0 and conflicted == 0
    assert index == {(9, 1, (OPP1, BASE, OPP2)): [("dup-seat", 0.0)]}


def test_equal_threshold_decides_not_above_zero_spread_and_positive_se(tmp_path: Path) -> None:
    # Zero spread: difference == 100.0 pp == threshold_pp must yield NOT_ABOVE (not ABOVE).
    sweep_player = _ScriptedPlayer(tmp_path / "sweep", _variant_sweeps)
    zero_spread = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 11)),
        tested_seats=[0],
        budget_pairs=10,
        look_every_pairs=10,
        threshold_pp=100.0,
        play=sweep_player,
    )
    assert zero_spread["status"] == "DECIDED"
    assert zero_spread["answer"] == "NOT_ABOVE"

    # Positive SE: difference + half == threshold (interval upper bound hits threshold) -> NOT_ABOVE.
    interval, _, se = cluster_difference_stats([(s, 1.0 if s <= 30 else 0.0) for s in range(1, 41)])
    assert interval is not None and se is not None and se > 0.0
    upper_pp = interval.high * 100.0
    if upper_pp / 100.0 < interval.high:
        upper_pp = math.nextafter(upper_pp, math.inf)
    mixed_player = _ScriptedPlayer(tmp_path / "mixed", _thirty_wins_ten_ties)
    positive_se = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 41)),
        tested_seats=[0],
        budget_pairs=40,
        look_every_pairs=40,
        threshold_pp=upper_pp,
        play=mixed_player,
    )
    assert positive_se["status"] == "DECIDED"
    assert positive_se["answer"] == "NOT_ABOVE"


def test_paired_comparison_and_card_outcomes_never_import_strength_or_tiers() -> None:
    studio_dir = Path(paired_comparison.__file__).resolve().parent
    forbidden = {"strength", "tiers"}
    offending: list[str] = []
    for filename in ("paired_comparison.py", "card_outcomes.py"):
        tree = ast.parse((studio_dir / filename).read_text(encoding="utf-8"), filename=filename)
        import_count = 0
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                import_count += 1
                for alias in node.names:
                    parts = set(alias.name.split("."))
                    if parts & forbidden:
                        offending.append(f"{filename} imports forbidden module {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                import_count += 1
                module_parts = set((node.module or "").split("."))
                imported_names = {alias.name for alias in node.names}
                if module_parts & forbidden:
                    offending.append(f"{filename} imports from forbidden module {node.module}")
                if (
                    node.module in (None, "commander_lab.studio")
                    or (node.module or "").startswith(".")
                ) and (imported_names & forbidden):
                    offending.append(
                        f"{filename} imports forbidden symbol {imported_names & forbidden}"
                    )
        assert import_count > 0, f"{filename} unexpectedly parsed zero import statements"
    assert offending == []


def test_look_window_chunk_plan_keeps_seeds_and_assignment_when_games_per_jvm_changes() -> None:
    """#1587: the default 16 (was 6) only regroups the games of a look window into chunks.

    Every game is keyed by (arm, seat, seed), its game id by series, arm, seed and seat, never by
    the chunk it sits in; so the set of games, the seat of each seed and the seed order inside one
    (arm, seat) are the same for every ``games_per_jvm``.
    """
    units = [(seed, seat) for seed in range(1000, 1010) for seat in (0, 1, 2, 3)]

    def games_of(plan: list[tuple[str, int, list[int]]]) -> list[tuple[str, int, int]]:
        return [(arm, seat, seed) for arm, seat, seeds in plan for seed in seeds]

    plans = {
        per_jvm: paired_comparison.plan_look_window_chunks(units, workers=4, games_per_jvm=per_jvm)
        for per_jvm in (1, 6, 16, 24)
    }
    expected = sorted((arm, seat, seed) for arm in paired_comparison.ARMS for seed, seat in units)
    for per_jvm, plan in plans.items():
        assert sorted(games_of(plan)) == expected, per_jvm
        assert all(len(seeds) <= per_jvm for _arm, _seat, seeds in plan)
        for arm in paired_comparison.ARMS:
            for seat in (0, 1, 2, 3):
                in_cell = [seed for a, st, seed in games_of(plan) if (a, st) == (arm, seat)]
                assert in_cell == sorted(in_cell) == [s for s, u_seat in units if u_seat == seat]
    # the chunk plan itself does change: that is the whole effect of the new default
    assert plans[6] != plans[16]
    assert games_of(plans[16]) != [] and len(plans[16]) < len(plans[6])
    # a short window is capped by ceil(games / workers), so 16 and 24 give the same chunks there
    short = [(seed, seat) for seed in (1, 2, 3) for seat in (0, 1)]
    assert paired_comparison.plan_look_window_chunks(
        short, workers=4, games_per_jvm=16
    ) == paired_comparison.plan_look_window_chunks(short, workers=4, games_per_jvm=24)


def test_parallel_window_player_matches_sequential_statistics_and_early_stops(
    tmp_path: Path,
) -> None:
    units = [(seed, seat) for seed in (1, 2) for seat in (0, 1)]
    chunks = paired_comparison.plan_look_window_chunks(units, workers=2, games_per_jvm=3)
    assert chunks == [
        ("base", 0, [1, 2]),
        ("base", 1, [1, 2]),
        ("variant", 0, [1, 2]),
        ("variant", 1, [1, 2]),
    ]

    seq_player = _ScriptedPlayer(
        tmp_path / "seq",
        _variant_sweeps,
        fail=lambda arm, seed, seat: "EngineError" if (arm, seed, seat) == ("base", 3, 0) else None,
    )
    par_inner = _ScriptedPlayer(
        tmp_path / "par",
        _variant_sweeps,
        fail=lambda arm, seed, seat: "EngineError" if (arm, seed, seat) == ("base", 3, 0) else None,
    )
    progress_seen: list[int] = []

    base_deck = SimpleNamespace(deck_id=BASE)
    var_deck = SimpleNamespace(deck_id=VARIANT)
    opp_decks = [SimpleNamespace(deck_id=OPP1), SimpleNamespace(deck_id=OPP2)]
    par_player = paired_comparison.parallel_window_player(
        tmp_path / "par",
        series_id="eq",
        base_deck=base_deck,  # type: ignore[arg-type]
        variant_deck=var_deck,  # type: ignore[arg-type]
        opponents=opp_decks,  # type: ignore[arg-type]
        paths_by_deck_id={},
        seeds=list(range(1, 21)),
        tested_seats=[0, 1],
        budget_pairs=40,
        look_every_pairs=10,
        workers=4,
        games_per_jvm=6,
        play_single=par_inner,
        on_pair_done=progress_seen.append,
    )

    seq_res = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 21)),
        tested_seats=[0, 1],
        budget_pairs=40,
        look_every_pairs=10,
        play=seq_player,
    )
    par_res = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, 21)),
        tested_seats=[0, 1],
        budget_pairs=40,
        look_every_pairs=10,
        play=par_player,
    )

    for key in (
        "status",
        "answer",
        "stop_reason",
        "pairs_played",
        "pairs_completed",
        "pairs_censored",
        "looks_used",
        "looks_planned",
        "base_rate",
        "variant_rate",
        "difference_pp",
        "difference_ci95_pp",
        "decision_ci_pp",
        "sign_test_p_value",
        "seeds",
    ):
        assert par_res[key] == seq_res[key], key  # type: ignore[literal-required]
    # Look 3 (30 pairs) decides, so pairs 31..40 were never scheduled or played
    assert len(par_inner.calls) == len(seq_player.calls) == seq_res["pairs_played"] * 2
    assert progress_seen[-1] == seq_res["pairs_played"]


def test_parallel_window_player_announces_each_played_game_before_the_pair_is_done(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Progress per game: every game of a chunk is announced when the engine has played it, before
    the chunk returns, and the pair counting and the results are those of a run without it."""
    deck_ids = ("b", "v", "o1", "o2", "o3")
    decks = {d: SimpleNamespace(deck_id=d) for d in deck_ids}
    events: list[str] = []

    def fake_play_recorded_games(  # type: ignore[no-untyped-def]
        _data, _paths, series_games, *, on_played=None, on_game=None, **_kwargs
    ):
        for game in series_games:
            if on_played is not None:
                on_played(game.game_id)
        for game in series_games:
            if on_game is not None:
                on_game({"game_id": game.game_id})
        return [{"game_id": g.game_id, "seed": g.seed} for g in series_games]

    monkeypatch.setattr(
        "commander_lab.studio.play_batch.play_recorded_games", fake_play_recorded_games
    )
    monkeypatch.setattr(
        paired_comparison,
        "_summary_to_played_game",
        lambda _s: {"exposure": None, "failure_class": None},
    )
    played: list[tuple[str, int, int]] = []
    pair_counts: list[int] = []

    def on_played(arm: str, seed: int, seat: int) -> None:
        played.append((arm, seed, seat))
        events.append("played")

    def on_pair(count: int) -> None:
        pair_counts.append(count)
        events.append("pair")

    player = paired_comparison.parallel_window_player(
        tmp_path,
        series_id="prog",
        base_deck=decks["b"],  # type: ignore[arg-type]
        variant_deck=decks["v"],  # type: ignore[arg-type]
        opponents=[decks["o1"], decks["o2"], decks["o3"]],  # type: ignore[arg-type]
        paths_by_deck_id={d: tmp_path / f"{d}.json" for d in deck_ids},
        seeds=[1, 2, 3],
        tested_seats=[0],
        budget_pairs=3,
        look_every_pairs=3,
        workers=1,
        games_per_jvm=6,
        series_pool=False,
        on_pair_done=on_pair,
        on_game_played=on_played,
    )
    player("base", 1, 0)  # runs the window of the three pairs
    assert sorted(played) == [(arm, seed, 0) for arm in ("base", "variant") for seed in (1, 2, 3)]
    assert pair_counts == [1, 2, 3]
    # all six games are announced before the first pair is counted as done
    assert events == ["played"] * 6 + ["pair"] * 3


def test_a_game_that_failed_is_not_announced_as_played(tmp_path: Path) -> None:
    played: list[tuple[str, int, int]] = []
    inner = _ScriptedPlayer(
        tmp_path,
        _variant_sweeps,
        fail=lambda arm, seed, seat: "EngineError" if (arm, seed) == ("base", 2) else None,
    )
    player = paired_comparison.parallel_window_player(
        tmp_path,
        series_id="prog2",
        base_deck=SimpleNamespace(deck_id=BASE),  # type: ignore[arg-type]
        variant_deck=SimpleNamespace(deck_id=VARIANT),  # type: ignore[arg-type]
        opponents=[SimpleNamespace(deck_id=OPP1), SimpleNamespace(deck_id=OPP2)],  # type: ignore[arg-type]
        paths_by_deck_id={},
        seeds=[1, 2],
        tested_seats=[0],
        budget_pairs=2,
        look_every_pairs=2,
        workers=1,
        games_per_jvm=1,
        play_single=inner,
        on_game_played=lambda *key: played.append(key),
    )
    player("base", 1, 0)
    assert sorted(played) == [("base", 1, 0), ("variant", 1, 0), ("variant", 2, 0)]


def test_play_recorded_games_forwards_explicit_series_engine_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio.play_batch import SeriesGame, play_recorded_games

    root = Path(__file__).resolve().parents[2]
    decks = [
        root / "data/decks/deckbau/chulane_current.json",
        root / "data/decks/precons/2026_lorehold_spirit.json",
    ]
    seen_commands: list[tuple[str, ...] | None] = []

    class _FakeRunner:
        def __init__(
            self,
            _data: str | Path,
            _headers: dict[str, tuple[str, dict[str, object]]],
            *,
            command: tuple[str, ...] | None,
            **_kwargs: object,
        ) -> None:
            self.command = command
            seen_commands.append(command)

        def run_batch(self, _items: object) -> list[object]:
            return [RuntimeError("stop-before-jvm")]

        def recorder_of(self, _sid: str) -> SimpleNamespace:
            return SimpleNamespace(close=lambda *_a, **_k: {"status": "failed"})

    monkeypatch.setattr("commander_lab.studio.play_batch.BatchRecordingRunner", _FakeRunner)
    monkeypatch.setattr(
        "commander_lab.studio.play_batch.close_recorded_game",
        lambda _rec, _out: {"game_id": "g1", "status": "failed", "failure_class": "Stopped"},
    )
    custom_cmd = (
        "java",
        "-XX:+UseSerialGC",
        "-Dcommanderlab.fullGame.gamesPerJvm=6",
        "-jar",
        "/x.jar",
        "full-game",
    )
    summaries = play_recorded_games(
        tmp_path,
        decks,
        [SeriesGame(1000, "g1")],
        private_card_repository=True,
        command=custom_cmd,
    )
    assert seen_commands == [custom_cmd]
    assert summaries == [{"game_id": "g1", "status": "failed", "failure_class": "Stopped"}]


# --- the series pool: long-lived JVMs across look windows (#1585) ---------------------------


class _FakePool:
    """Stands in for ``GamePool``: plays each task with a scripted player, in a chosen order."""

    def __init__(self, player: _ScriptedPlayer, *, reverse: bool = False) -> None:
        self.player = player
        self.reverse = reverse
        self.runs: list[list[object]] = []
        self.ahead: list[list[str]] = []
        self.closed = False
        self.results: dict[str, PlayedGame] = {}

    def run(self, tasks, *, on_played=None, on_done=None, should_cancel=None, record=None, ahead=()):  # type: ignore[no-untyped-def]  # fmt: skip
        self.runs.append(list(tasks))
        self.ahead.append([task.task_id for task in ahead])
        self.record = record
        out = {}
        for task in reversed(tasks) if self.reverse else tasks:
            if should_cancel is not None and should_cancel():
                break
            arm, seed, seat = task.task_id.split(":")
            played = self.player(arm, int(seed), int(seat))
            self.results[task.game_id] = played
            if on_played is not None and played["failure_class"] is None:
                on_played(task)
            summary = {"game_id": task.game_id, "status": "finished"}
            out[task.task_id] = summary
            if on_done is not None:
                on_done(task, summary)
        return out

    def summary(self) -> dict[str, object]:
        return {"executor": "fake-pool"}

    def close(self) -> None:
        self.closed = True


def _pool_player(
    tmp_path: Path, pool: _FakePool, monkeypatch: pytest.MonkeyPatch, **overrides: object
) -> paired_comparison.WindowPlayer:
    monkeypatch.setattr(
        paired_comparison,
        "_summary_to_played_game",
        lambda summary: pool.results[summary["game_id"]],
    )
    jar = tmp_path / "bridge.jar"
    jar.write_bytes(b"jar")  # the pool plans every game with the JAR's hash (S1, #1660)
    for deck_id in (BASE, VARIANT, OPP1, OPP2):
        # the pool plans every game with the hash of its deck files (S1, #1660)
        tmp_path.joinpath(f"{deck_id.split('/')[1]}.json").write_text(deck_id, encoding="utf-8")
    options: dict[str, object] = {
        "series_id": "pl",
        "base_deck": SimpleNamespace(deck_id=BASE),
        "variant_deck": SimpleNamespace(deck_id=VARIANT),
        "opponents": [SimpleNamespace(deck_id=OPP1), SimpleNamespace(deck_id=OPP2)],
        "paths_by_deck_id": {
            d: tmp_path / f"{d.split('/')[1]}.json" for d in (BASE, VARIANT, OPP1, OPP2)
        },
        "seeds": list(range(1, 21)),
        "tested_seats": [0, 1],
        "budget_pairs": 40,
        "look_every_pairs": 10,
        "workers": 4,
        "games_per_jvm": 6,
        "pool": pool,
        "derive_games": False,
        "command": ("java", "-jar", str(jar), "full-game"),
    }
    options.update(overrides)
    return paired_comparison.parallel_window_player(tmp_path, **options)  # type: ignore[arg-type]


@pytest.mark.parametrize("reverse", [False, True])
def test_the_pool_gives_the_series_of_the_sequential_player_whatever_the_completion_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reverse: bool
) -> None:
    fail = lambda arm, seed, seat: "EngineError" if (arm, seed, seat) == ("base", 3, 0) else None  # noqa: E731
    seq_player = _ScriptedPlayer(tmp_path / "seq", _variant_sweeps, fail=fail)
    pool = _FakePool(
        _ScriptedPlayer(tmp_path / "pool", _variant_sweeps, fail=fail), reverse=reverse
    )
    progress: list[int] = []
    player = _pool_player(tmp_path, pool, monkeypatch, on_pair_done=progress.append)

    common = {
        "base_deck_id": BASE,
        "variant_deck_id": VARIANT,
        "seeds": list(range(1, 21)),
        "tested_seats": [0, 1],
        "budget_pairs": 40,
        "look_every_pairs": 10,
    }
    seq_res = run_comparison_series(**common, play=seq_player)  # type: ignore[arg-type]
    pool_res = run_comparison_series(**common, play=player)  # type: ignore[arg-type]

    for key in (
        "status", "answer", "stop_reason", "pairs_played", "pairs_completed", "pairs_censored",
        "looks_used", "looks_planned", "base_rate", "variant_rate", "difference_pp",
        "difference_ci95_pp", "decision_ci_pp", "sign_test_p_value", "seeds", "failure_classes",
    ):  # fmt: skip
        assert pool_res[key] == seq_res[key], key  # type: ignore[literal-required]
    # the series stopped at look {looks_used}: the pool was asked for one run per window played
    # and never for a game beyond the stop
    assert len(pool.runs) == seq_res["looks_used"] < seq_res["looks_planned"]
    assert [len(run) for run in pool.runs] == [20] * len(pool.runs)
    assert sum(len(run) for run in pool.runs) == seq_res["pairs_played"] * 2
    # games offered ahead (#2492) are the next ones of the plan, at most four per worker
    plan = [f"{arm}:{s}:{t}" for s in range(1, 21) for t in (0, 1) for arm in ("base", "variant")]
    for index, offered in enumerate(pool.ahead, start=1):
        assert offered == plan[20 * index : 20 * index + 16]
    assert progress[-1] == seq_res["pairs_played"]
    # the pool belongs to the player: it stays open between windows and ends with close()
    assert pool.closed is False
    assert player.pool_summary() == {"executor": "fake-pool"}
    player.close()
    assert pool.closed is True


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"workers": 1}, []),
        # with baseline reuse only the variant's games are sure to be played at all
        ({"workers": 2, "reuse_baseline": True}, ["variant"]),
        ({"workers": 2}, ["base", "variant"]),
    ],
)
def test_which_games_the_pool_may_play_ahead(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    overrides: dict[str, object],
    expected: list[str],
) -> None:
    pool = _FakePool(_ScriptedPlayer(tmp_path / "p", _variant_sweeps))
    player = _pool_player(tmp_path, pool, monkeypatch, **overrides)
    player("base", 1, 0)
    assert len(pool.ahead) == 1
    assert sorted({task_id.split(":")[0] for task_id in pool.ahead[0]}) == expected


def test_the_pool_is_given_the_games_of_a_window_with_their_seeds_ids_and_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pool = _FakePool(_ScriptedPlayer(tmp_path / "p", _variant_sweeps))
    player = _pool_player(
        tmp_path,
        pool,
        monkeypatch,
        seeds=[10, 11],
        tested_seats=[0, 1],
        budget_pairs=4,
        look_every_pairs=4,
    )
    player("base", 10, 0)
    (window,) = pool.runs
    # base and variant of a unit sit next to each other; no chunk by (arm, seat), all in one list
    assert [(t.task_id, t.game_id) for t in window] == [
        ("base:10:0", "pl-base-s10-t0"),
        ("variant:10:0", "pl-variant-s10-t0"),
        ("base:10:1", "pl-base-s10-t1"),
        ("variant:10:1", "pl-variant-s10-t1"),
        ("base:11:0", "pl-base-s11-t0"),
        ("variant:11:0", "pl-variant-s11-t0"),
        ("base:11:1", "pl-base-s11-t1"),
        ("variant:11:1", "pl-variant-s11-t1"),
    ]
    names = lambda task: [Path(p).stem for p in task.deck_paths]  # noqa: E731
    by_id = {t.task_id: t for t in window}
    # the contender sits in the tested seat, the opponents keep their order around it
    assert names(by_id["base:10:0"]) == ["base", "opp1", "opp2"]
    assert names(by_id["variant:10:1"]) == ["opp2", "variant", "opp1"]
    assert {t.seed for t in window} == {10, 11}


def test_a_series_resumed_in_the_middle_of_a_window_asks_the_pool_for_the_missing_games_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pool = _FakePool(_ScriptedPlayer(tmp_path / "p", _variant_sweeps))
    done = {
        # A recorded failure stays censored and is never replayed (#2226);
        # an unfinished record (failure_class None) would replay instead.
        (arm, seed, 0): {"exposure": None, "failure_class": "EngineError"}
        for seed in (1, 2)
        for arm in ("base", "variant")
    }
    player = _pool_player(
        tmp_path,
        pool,
        monkeypatch,
        seeds=[1, 2, 3, 4],
        tested_seats=[0],
        budget_pairs=4,
        look_every_pairs=4,
        preloaded=done,
    )
    player("base", 3, 0)
    assert [t.task_id for t in pool.runs[0]] == [
        "base:3:0",
        "variant:3:0",
        "base:4:0",
        "variant:4:0",
    ]


def test_cancelling_a_pool_series_raises_the_cancel_error_and_stops_handing_out_games(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pool = _FakePool(_ScriptedPlayer(tmp_path / "p", _variant_sweeps))
    flag = {"stop": False}

    class Stopped(Exception):
        pass

    player = _pool_player(
        tmp_path,
        pool,
        monkeypatch,
        is_cancelled=lambda: flag["stop"],
        cancel_error_factory=Stopped,
        on_game_result=lambda *_a: flag.update(stop=True),
    )
    with pytest.raises(Stopped):
        player("base", 1, 0)
    assert len(pool.player.calls) == 1  # the pool saw the flag after the first game ended


def test_a_pool_series_plans_complete_tasks_and_a_manifest_and_journals_through_the_pool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """S1 (#1660): every planned game is in the manifest before the first one is played."""
    from commander_lab.studio import series_record

    pool = _FakePool(_ScriptedPlayer(tmp_path / "p", _variant_sweeps))
    player = _pool_player(
        tmp_path,
        pool,
        monkeypatch,
        seeds=[10, 11],
        tested_seats=[0, 1],
        budget_pairs=4,
        look_every_pairs=2,
    )
    player("base", 10, 0)
    record = pool.record
    assert isinstance(record, series_record.SeriesRecord)
    manifest = json.loads(record.manifest_path.read_text(encoding="utf-8"))
    assert record.manifest_path.parent.name == "pl"
    # both windows (4 pairs, 8 games) are in the manifest, not only the first one
    assert len(manifest["games"]) == 8 and len(pool.runs[0]) == 4
    task = pool.runs[0][0]
    assert task.seat_styles == (0.5, 0.5, 0.5) and len(set(task.deck_sha256)) == 3
    assert task.deck_sha256[0] == series_record.file_sha256(task.deck_paths[0])
    assert task.jar_sha256 == hashlib.sha256(b"jar").hexdigest()
    assert task.game_key is not None and manifest["games"][0]["game_key"] == task.game_key


@pytest.mark.parametrize("skip_forced", [False, True])
def test_the_manifest_key_of_a_pool_series_is_the_game_key_of_its_pin_and_command_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, skip_forced: bool
) -> None:
    """S1 (#1660): the configured engine pin and the command's forced-pass switch are in the key."""
    from commander_lab.studio import game_pool, series_record

    pin = "c" * 40
    monkeypatch.setattr(paired_comparison, "canonical_xmage_engine_pin", lambda: pin)
    for name in game_pool.JVM_ENV_OPTION_NAMES:
        monkeypatch.delenv(name, raising=False)
    jar = tmp_path / "bridge.jar"
    flag = f"-Dcommanderlab.fullGame.skipForcedDecisions={str(skip_forced).lower()}"
    pool = _FakePool(_ScriptedPlayer(tmp_path / "p", _variant_sweeps))
    player = _pool_player(
        tmp_path, pool, monkeypatch, command=("java", flag, "-jar", str(jar), "full-game")
    )
    player("base", 1, 0)
    manifest = json.loads(pool.record.manifest_path.read_text(encoding="utf-8"))
    keys = {game["game_id"]: game["game_key"] for game in manifest["games"]}
    assert pool.runs and pool.runs[0]
    for task in pool.runs[0]:
        expected = series_record.game_key(
            jar_sha256=hashlib.sha256(b"jar").hexdigest(),
            engine_pin=pin,
            pilot_fingerprints=[game_pool.seat_pilot_fingerprint(0.5)] * len(task.deck_paths),
            seat_styles=[0.5] * len(task.deck_paths),
            deck_sha256=[series_record.file_sha256(path) for path in task.deck_paths],
            seed=task.seed,
            strategy="generic",
            table_options=None,
            skip_forced_decisions=skip_forced,
            round_limit=None,
            jvm_options={"nested_copy_skip": None, "env_options": {}, "command_options": None},
        )
        assert task.game_key == expected and keys[task.game_id] == expected
        assert task.engine_pin == pin and task.skip_forced_decisions is skip_forced


def test_the_task_of_a_pool_series_carries_the_jvm_options_of_its_command_and_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """S1 Rest (#1660): mana-copy switch and JVM option variables reach the task and its key."""
    from commander_lab.studio import game_pool

    for name in game_pool.JVM_ENV_OPTION_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("JAVA_TOOL_OPTIONS", "-Dsome.flag=1")
    jar = tmp_path / "bridge.jar"
    command = ("java", "-Dcommanderlab.nestedCopySkip=false", "-jar", str(jar), "full-game")
    pool = _FakePool(_ScriptedPlayer(tmp_path / "p", _variant_sweeps))
    player = _pool_player(tmp_path, pool, monkeypatch, command=command)
    player("base", 1, 0)
    digest = game_pool.jvm_env_digest("-Dsome.flag=1")
    expected = {
        "nested_copy_skip": False,
        "env_options": {"JAVA_TOOL_OPTIONS": digest},
        "command_options": None,
    }
    assert pool.runs and pool.runs[0]
    assert all(task.jvm_options == expected for task in pool.runs[0])
    manifest = json.loads(pool.record.manifest_path.read_text(encoding="utf-8"))
    keys = {game["game_id"]: game["game_key"] for game in manifest["games"]}
    assert all(keys[task.game_id] == task.game_key for task in pool.runs[0])


def test_a_pool_series_without_a_bridge_jar_plans_no_game(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio.game_pool import GamePoolError

    pool = _FakePool(_ScriptedPlayer(tmp_path / "p", _variant_sweeps))
    player = _pool_player(tmp_path, pool, monkeypatch, command=("wrapper", "full-game"))
    with pytest.raises(GamePoolError, match="JAR"):
        player("base", 1, 0)
    assert pool.runs == []  # nothing handed to the pool


def test_a_determinism_violation_ends_the_window_player(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio.series_record import DeterminismViolation

    pool = _FakePool(_ScriptedPlayer(tmp_path / "p", _variant_sweeps))

    def violating_run(tasks, **_kwargs):  # type: ignore[no-untyped-def]
        raise DeterminismViolation(tasks[0].game_key, ["a" * 64, "b" * 64], ["g1", "g2"])

    pool.run = violating_run  # type: ignore[method-assign]
    player = _pool_player(tmp_path, pool, monkeypatch)
    with pytest.raises(DeterminismViolation, match="DETERMINISM_VIOLATION"):
        player("base", 1, 0)


def test_a_pool_series_takes_the_wall_limit_of_its_seat_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio import table_spec

    created: list[dict[str, object]] = []

    class _Recorded:
        def __init__(self, folder: object, **kwargs: object) -> None:
            created.append(kwargs)

        def run(self, tasks, *, on_done=None, **_kwargs):  # type: ignore[no-untyped-def]
            for task in tasks:
                on_done(task, {"game_id": task.game_id, "status": "failed"})
            return {}

        def close(self) -> None:
            pass

    monkeypatch.setattr("commander_lab.studio.game_pool.GamePool", _Recorded)
    monkeypatch.setattr(table_spec, "game_wall_limit_seconds", lambda seats: 100.0 * seats)
    monkeypatch.setattr(
        paired_comparison,
        "_summary_to_played_game",
        lambda _s: {"exposure": None, "failure_class": "X"},
    )
    tmp_path.joinpath("x.json").write_text("{}", encoding="utf-8")
    jar = tmp_path / "bridge.jar"
    jar.write_bytes(b"jar")
    player = paired_comparison.parallel_window_player(
        tmp_path,
        derive_games=False,
        series_id="wl",
        base_deck=SimpleNamespace(deck_id=BASE),  # type: ignore[arg-type]
        variant_deck=SimpleNamespace(deck_id=VARIANT),  # type: ignore[arg-type]
        opponents=[SimpleNamespace(deck_id=OPP1), SimpleNamespace(deck_id=OPP2)],  # type: ignore[list-item]
        paths_by_deck_id={d: tmp_path / "x.json" for d in (BASE, VARIANT, OPP1, OPP2)},
        seeds=[1],
        tested_seats=[0],
        budget_pairs=1,
        look_every_pairs=1,
        workers=1,
        games_per_jvm=6,
        series_pool=True,
        command=("java", "-jar", str(jar), "full-game"),
    )
    player("base", 1, 0)
    assert created[0]["game_wall_limit_seconds"] == 300.0  # three seats


def test_the_pool_switch_turns_it_off_and_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    created: list[dict[str, object]] = []

    class _Recorded:
        def __init__(self, folder: object, **kwargs: object) -> None:
            created.append({"folder": folder, **kwargs})

        def run(self, tasks, *, on_done=None, **_kwargs):  # type: ignore[no-untyped-def]
            for task in tasks:
                on_done(task, {"game_id": task.game_id, "status": "failed"})
            return {}

        def summary(self) -> dict[str, object]:
            return {}

        def close(self) -> None:
            created.append({"closed": True})

    monkeypatch.setattr("commander_lab.studio.game_pool.GamePool", _Recorded)
    monkeypatch.setenv("COMMANDER_LAB_STUDIO_SERIES_POOL", "0")
    tmp_path.joinpath("x.json").write_text("{}", encoding="utf-8")
    tmp_path.joinpath("b.jar").write_bytes(b"jar")  # the pool plans with the JAR's hash
    monkeypatch.chdir(tmp_path)
    options = {
        "series_id": "sw",
        "base_deck": SimpleNamespace(deck_id=BASE),
        "variant_deck": SimpleNamespace(deck_id=VARIANT),
        "opponents": [SimpleNamespace(deck_id=OPP1), SimpleNamespace(deck_id=OPP2)],
        "paths_by_deck_id": {d: tmp_path / "x.json" for d in (BASE, VARIANT, OPP1, OPP2)},
        "seeds": [1],
        "tested_seats": [0],
        "budget_pairs": 1,
        "look_every_pairs": 1,
        "workers": 3,
        "games_per_jvm": 6,
        "command": ("java", "-jar", "b.jar", "full-game"),
        "derive_games": False,
    }
    off = paired_comparison.parallel_window_player(tmp_path, **options)  # type: ignore[arg-type]
    assert off.pool_summary() is None and created == []

    monkeypatch.setenv("COMMANDER_LAB_STUDIO_SERIES_POOL", "1")
    monkeypatch.setattr(
        paired_comparison,
        "_summary_to_played_game",
        lambda _s: {"exposure": None, "failure_class": "X"},
    )
    on = paired_comparison.parallel_window_player(tmp_path, **options)  # type: ignore[arg-type]
    assert created == []  # nothing starts before the first window
    on("base", 1, 0)
    assert created[0]["workers"] == 3
    assert created[0]["private_card_repository"] is True  # parallel JVMs: own card repository
    assert created[0]["command"] == ("java", "-jar", "b.jar", "full-game")
    on.close()
    assert created[-1] == {"closed": True}


def test_the_default_pool_covers_tables_with_a_wall_limit_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the switch the pool is the default wherever ``GAME_WALL_LIMIT_SECONDS`` defines a
    wall-clock limit (2 to 8 seats); seat counts outside that map keep the chunked path, and an
    explicit switch still wins either way."""
    from commander_lab.studio.game_pool import SERIES_POOL_ENV, series_pool_enabled

    monkeypatch.delenv(SERIES_POOL_ENV, raising=False)
    assert series_pool_enabled() is True
    assert [series_pool_enabled(n) for n in (2, 3, 4, 5, 6, 7, 8, 9)] == [
        True,
        True,
        True,
        True,
        True,
        True,
        True,
        False,
    ]
    monkeypatch.setenv(SERIES_POOL_ENV, "1")
    assert series_pool_enabled(9) is True
    monkeypatch.setenv(SERIES_POOL_ENV, "off")
    assert series_pool_enabled(4) is False
    assert series_pool_enabled(5) is False


def test_a_five_seat_series_without_the_switch_runs_chunked_not_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With 2-8 seat wall limits defined, a 5-seat series plans cleanly on the pool without
    raising 'keine Wandzeit-Grenze', while an out-of-map seat count (9) without the switch falls
    back to the chunked path and creates no pool."""
    from commander_lab.studio.game_pool import SERIES_POOL_ENV

    created: list[object] = []

    class _Recorded:
        def __init__(self, *_a: object, **kw: object) -> None:
            created.append(kw)

        def run(self, tasks, *, on_done=None, **_kw):  # type: ignore[no-untyped-def]
            for task in tasks:
                if on_done is not None:
                    on_done(task, {"game_id": task.game_id, "status": "failed"})
            return {}

        def summary(self) -> dict[str, object]:
            return {"workers": 1}

        def close(self) -> None:
            return None

    monkeypatch.setattr("commander_lab.studio.game_pool.GamePool", _Recorded)
    monkeypatch.setattr(
        paired_comparison,
        "_summary_to_played_game",
        lambda _s: {"exposure": None, "failure_class": "X"},
    )
    monkeypatch.delenv(SERIES_POOL_ENV, raising=False)
    tmp_path.joinpath("x.json").write_text("{}", encoding="utf-8")
    tmp_path.joinpath("b.jar").write_bytes(b"jar")
    monkeypatch.chdir(tmp_path)
    opponents_5 = [SimpleNamespace(deck_id=f"opp{i}") for i in range(4)]
    player_5 = paired_comparison.parallel_window_player(
        tmp_path,
        series_id="five",
        base_deck=SimpleNamespace(
            deck_id=BASE, commander_names=("Chulane",), mainboard=(), sideboard=()
        ),  # type: ignore[arg-type]
        variant_deck=SimpleNamespace(
            deck_id=VARIANT, commander_names=("Chulane",), mainboard=(), sideboard=()
        ),  # type: ignore[arg-type]
        opponents=opponents_5,  # type: ignore[arg-type]
        paths_by_deck_id={
            d: tmp_path / "x.json" for d in (BASE, VARIANT, *(o.deck_id for o in opponents_5))
        },
        seeds=[1],
        tested_seats=[0],
        budget_pairs=1,
        look_every_pairs=1,
        workers=1,
        games_per_jvm=1,
        command=("java", "-jar", "b.jar", "full-game"),
        derive_games=False,
    )
    assert created == []  # lazy pool creation on first window
    player_5("base", 1, 0)
    assert len(created) == 1
    assert created[0]["game_wall_limit_seconds"] == 2700.0  # type: ignore[index]
    player_5.close()

    created.clear()
    opponents_9 = [SimpleNamespace(deck_id=f"opp{i}") for i in range(8)]
    player_9 = paired_comparison.parallel_window_player(
        tmp_path,
        series_id="nine",
        base_deck=SimpleNamespace(
            deck_id=BASE, commander_names=("Chulane",), mainboard=(), sideboard=()
        ),  # type: ignore[arg-type]
        variant_deck=SimpleNamespace(
            deck_id=VARIANT, commander_names=("Chulane",), mainboard=(), sideboard=()
        ),  # type: ignore[arg-type]
        opponents=opponents_9,  # type: ignore[arg-type]
        paths_by_deck_id={
            d: tmp_path / "x.json" for d in (BASE, VARIANT, *(o.deck_id for o in opponents_9))
        },
        seeds=[1],
        tested_seats=[0],
        budget_pairs=1,
        look_every_pairs=1,
        workers=1,
        games_per_jvm=1,
        command=("java", "-jar", "b.jar", "full-game"),
        derive_games=False,
    )
    assert player_9.pool_summary() is None and created == []


def test_a_series_refuses_games_of_two_pilot_fingerprints() -> None:
    """#1658: the fingerprint, not the constant version string, is the pilot identity; a
    game without one never pools with a game that has one."""
    from commander_lab.studio import paired_comparison as pc

    def game(fingerprint: str | None) -> dict[str, object]:
        return {
            "game_id": f"g-{fingerprint}",
            "engine_commit": "c",
            "pilot": "GenericCommanderPilot 1.0.0",
            "pilot_fingerprint": fingerprint,
            "decision_policy": "p",
        }

    same, _ = pc._check_provenance([game("a" * 64), game("a" * 64)], allow_mixed=False)  # type: ignore[list-item]
    assert same["pilot"] == ["fp:" + "a" * 64]
    for other in ("b" * 64, None):
        with pytest.raises(ValueError, match="mixed pilot versions"):
            pc._check_provenance([game("a" * 64), game(other)], allow_mixed=False)  # type: ignore[list-item]


# --- S1 (#1660): a determinism violation in the journal ends the series on every path ---------


def _stored_series_with_journal(folder: Path, series_id: str, *, violation: bool) -> None:
    """A failed series on disk that is otherwise resumable, with a manifest and a journal."""
    from commander_lab.studio import series_record
    from commander_lab.studio.games import games_folder

    games = games_folder(folder)
    raw = {
        "series_id": series_id,
        "status": "failed",
        "error": "worker exited",  # an ordinary error: the series would be resumable
        "opponent_deck_ids": ["opp/1"],
        "seed_plan": {"first_seed": 1, "seeds_planned": 1},
        "tested_seats": [0],
        "budget_pairs": 1,
        "threshold_pp": 5.0,
    }
    games.joinpath(f"{series_id}.paired.json").write_text(json.dumps(raw), encoding="utf-8")
    decks = games / "paired_decks" / series_id
    decks.mkdir(parents=True)
    decks.joinpath("base-a.json").write_text("{}", encoding="utf-8")
    decks.joinpath("variant-a.json").write_text("{}", encoding="utf-8")
    key = "k" * 64
    record = series_record.SeriesRecord.open(
        folder,
        series_id,
        games=[{"game_id": "g1", "game_key": key}, {"game_id": "g2", "game_key": key}],
        table_hash=None,
        table=None,
    )
    record.record("g1", {"status": "finished", "semantic_transcript_sha256": "a" * 64})
    second = "b" * 64 if violation else "a" * 64
    try:
        record.record("g2", {"status": "finished", "semantic_transcript_sha256": second})
    except series_record.DeterminismViolation:
        assert violation


@pytest.mark.parametrize("pool_switch", [None, "1"])
def test_a_series_with_a_determinism_violation_in_its_journal_is_not_resumable_on_any_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pool_switch: str | None
) -> None:
    from commander_lab.studio import paired_series

    if pool_switch is None:
        monkeypatch.setenv("COMMANDER_LAB_STUDIO_SERIES_POOL", "0")  # chunked path
    else:
        monkeypatch.setenv("COMMANDER_LAB_STUDIO_SERIES_POOL", pool_switch)  # pool path
    manager = paired_series.PairedSeriesManager()
    _stored_series_with_journal(tmp_path, "clean", violation=False)
    _stored_series_with_journal(tmp_path, "violated", violation=True)
    clean = manager.get_series(tmp_path, "clean")
    assert clean is not None and clean["resumable"] is True  # the control: same files, no violation
    violated = manager.get_series(tmp_path, "violated")
    assert violated is not None and violated["resumable"] is False
    with pytest.raises(ValueError, match=r"DETERMINISM_VIOLATION.*nicht fortsetzbar"):
        manager.resume_series(tmp_path, "violated", play_override=lambda *_a: {})  # type: ignore[arg-type,return-value]
    assert manager.get_job("violated") is None  # no job, no lock left behind


def test_a_journal_without_a_readable_manifest_blocks_the_resume(tmp_path: Path) -> None:
    from commander_lab.studio import paired_series, series_record

    _stored_series_with_journal(tmp_path, "nomani", violation=False)
    series_record.series_folder(tmp_path, "nomani").joinpath("manifest.json").unlink()
    manager = paired_series.PairedSeriesManager()
    view = manager.get_series(tmp_path, "nomani")
    assert view is not None and view["resumable"] is False
    with pytest.raises(series_record.ManifestMismatch, match="nicht prüfbar"):
        manager.resume_series(tmp_path, "nomani", play_override=lambda *_a: {})  # type: ignore[arg-type,return-value]


def test_the_series_status_shows_the_unguarded_count_and_unknown_without_a_journal(
    tmp_path: Path,
) -> None:
    from commander_lab.studio import paired_series, series_record

    manager = paired_series.PairedSeriesManager()
    _stored_series_with_journal(tmp_path, "guarded", violation=False)
    record = series_record.SeriesRecord.open(
        tmp_path,
        "guarded",
        games=[{"game_id": "g1", "game_key": "k" * 64}, {"game_id": "g2", "game_key": "k" * 64}],
        table_hash=None,
        table=None,
    )
    record.record("g2", {"status": "finished", "semantic_transcript_sha256": None})  # no hash
    view = manager.get_series(tmp_path, "guarded")
    assert view is not None
    assert view["determinism_guard"] == {
        "violation": False,
        "unguarded": 1,
        "finished": 2,
        "comparable_keys": 1,
    }
    _stored_series_with_journal(tmp_path, "violated", violation=True)
    violated = manager.get_series(tmp_path, "violated")
    assert violated is not None
    assert violated["determinism_guard"] == {
        "violation": True,
        "unguarded": None,
        "finished": None,
        "comparable_keys": None,
    }
    series_record.series_folder(tmp_path, "guarded").joinpath("journal.jsonl").unlink()
    unknown = manager.get_series(tmp_path, "guarded")  # chunked path: no journal, never "0 of 0"
    assert unknown is not None and unknown["determinism_guard"] is None
    series_record.series_folder(tmp_path, "violated").joinpath("manifest.json").unlink()
    broken = manager.get_series(tmp_path, "violated")
    assert broken is not None and "nicht prüfbar" in str(broken["determinism_guard"])


def test_the_guard_without_a_finished_game_is_unknown_and_never_zero_of_zero(
    tmp_path: Path,
) -> None:
    """S1 Rest: a journal with no finished game gives no counts (0/0 would read as all guarded)."""
    from commander_lab.studio import series_record

    record = series_record.SeriesRecord.open(
        tmp_path,
        "nofin",
        games=[{"game_id": "g1", "game_key": "k" * 64}, {"game_id": "g2", "game_key": "j" * 64}],
        table_hash=None,
        table=None,
    )
    assert series_record.series_guard(tmp_path, "nofin") is None  # no journal yet
    record.record("g1", {"status": "failed", "failure_class": "TimeLimit"})
    unknown = {"violation": False, "unguarded": None, "finished": None, "comparable_keys": None}
    assert series_record.series_guard(tmp_path, "nofin") == unknown
    record.record("g2", {"status": "finished", "semantic_transcript_sha256": "a" * 64})
    assert series_record.series_guard(tmp_path, "nofin") == {
        "violation": False,
        "unguarded": 0,
        "finished": 1,
        "comparable_keys": 0,  # one game per key: nothing is comparable, nothing was compared
    }


def test_comparable_keys_counts_keys_with_two_different_guarded_games(tmp_path: Path) -> None:
    from commander_lab.studio import series_record

    keys = {"g1": "a" * 64, "g2": "a" * 64, "g3": "a" * 64, "g4": "b" * 64, "g5": "c" * 64}
    record = series_record.SeriesRecord.open(
        tmp_path,
        "cmp",
        games=[{"game_id": gid, "game_key": key} for gid, key in keys.items()],
        table_hash=None,
        table=None,
    )
    same = {"status": "finished", "semantic_transcript_sha256": "d" * 64}
    record.record("g1", same)
    record.record("g1", same)  # the same game twice is one game, not two
    assert record.comparable_keys() == 0
    record.record("g2", same)  # key a: two different games
    record.record("g4", same)  # key b: one game
    record.record("g5", {"status": "finished", "semantic_transcript_sha256": None})  # unguarded
    assert record.comparable_keys() == 1
    record.record("g3", same)
    assert record.comparable_keys() == 1  # still one key, now with three games
    guard = series_record.series_guard(tmp_path, "cmp")
    assert guard is not None and guard["comparable_keys"] == 1
    assert (guard["unguarded"], guard["finished"]) == (1, 5)


def test_the_series_list_carries_the_guard_of_every_series_and_unknown_without_a_journal(
    tmp_path: Path,
) -> None:
    """S1 Rest: "unbewacht n/N" is a read field of list_series, unknown stays None."""
    from commander_lab.studio import paired_series, series_record

    manager = paired_series.PairedSeriesManager()
    for name in ("paired-guarded", "paired-plain", "paired-violated"):
        _stored_series_with_journal(tmp_path, name, violation=name.endswith("violated"))
    series_record.series_folder(tmp_path, "paired-plain").joinpath("journal.jsonl").unlink()
    rows = {str(row["series_id"]): row for row in manager.list_series(tmp_path)}
    assert set(rows) == {"paired-guarded", "paired-plain", "paired-violated"}
    assert rows["paired-guarded"]["determinism_guard"] == {
        "violation": False,
        "unguarded": 0,
        "finished": 2,
        "comparable_keys": 1,
    }
    assert rows["paired-plain"]["determinism_guard"] is None  # no journal: unknown, never 0/0
    violated = rows["paired-violated"]["determinism_guard"]
    assert isinstance(violated, dict) and violated["violation"] is True
    series_record.series_folder(tmp_path, "paired-guarded").joinpath("manifest.json").unlink()
    broken = {str(r["series_id"]): r for r in manager.list_series(tmp_path)}["paired-guarded"]
    assert "nicht prüfbar" in str(broken["determinism_guard"])


def test_g3_an_unreadable_guard_stays_unknown_and_never_becomes_zero_of_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``_guard_of`` turns a ValueError into ``None`` (unknown): the table would read "0/0"."""
    from commander_lab.studio import paired_series

    for bad_id in ("a/b", "..", "x\\y", ""):
        assert paired_series._guard_of(tmp_path, bad_id) is None, bad_id
    calls: list[str] = []

    def refuse(_folder: object, series_id: str) -> dict[str, object] | None:
        calls.append(series_id)
        raise ValueError("ungültige Serien-Kennung")

    monkeypatch.setattr(paired_series, "series_guard", refuse)
    got = paired_series._guard_of(tmp_path, "paired-x")
    assert calls == ["paired-x"] and got is None
    # a stored series whose id the guard cannot read is still listed, its guard unknown (None)
    _stored_series_with_journal(tmp_path, "paired-listed", violation=False)
    row = {
        str(r["series_id"]): r for r in paired_series.PairedSeriesManager().list_series(tmp_path)
    }
    assert row["paired-listed"]["determinism_guard"] is None


def test_g3_list_series_survives_oserror_when_reading_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``_guard_of`` catches ``OSError`` from reading the journal so ``list_series`` never fails."""
    from commander_lab.studio import paired_series

    _stored_series_with_journal(tmp_path, "paired-oserr", violation=False)
    real_open = Path.open

    def unreadable_journal(self: Path, *args: object, **kwargs: object) -> object:
        if self.name == "journal.jsonl":
            raise PermissionError("Journal nicht lesbar")
        return real_open(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "open", unreadable_journal)
    guard = paired_series._guard_of(tmp_path, "paired-oserr")
    assert isinstance(guard, dict) and "Journal nicht lesbar" in str(guard.get("error"))
    rows = {
        str(r["series_id"]): r for r in paired_series.PairedSeriesManager().list_series(tmp_path)
    }
    assert "paired-oserr" in rows
    listed_guard = rows["paired-oserr"]["determinism_guard"]
    assert isinstance(listed_guard, dict) and "Journal nicht lesbar" in str(
        listed_guard.get("error")
    )


@pytest.mark.parametrize("pool_switch", [None, "1"])
def test_k5_a_real_violation_of_an_old_key_series_is_reported_as_violation_not_as_key_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pool_switch: str | None
) -> None:
    """Order of ``resume_series``: the determinism violation is checked BEFORE the key version.

    A series of the old key version (manifest without ``game_key_schema``) whose journal shows a
    real violation stays a ``DETERMINISM_VIOLATION`` (binding on every path); only a series of
    the old version without a violation gets the "neue Serie starten" text.
    """
    from commander_lab.studio import paired_series, series_record

    if pool_switch is None:
        monkeypatch.setenv("COMMANDER_LAB_STUDIO_SERIES_POOL", "0")
    else:
        monkeypatch.setenv("COMMANDER_LAB_STUDIO_SERIES_POOL", pool_switch)
    manager = paired_series.PairedSeriesManager()
    for name, violation in (("legviol", True), ("legclean", False)):
        _stored_series_with_journal(tmp_path, name, violation=violation)
        path = series_record.series_folder(tmp_path, name) / "manifest.json"
        legacy = json.loads(path.read_text(encoding="utf-8"))
        del legacy["game_key_schema"]
        path.write_text(json.dumps(legacy), encoding="utf-8")
    assert series_record.series_key_problem(tmp_path, "legviol") is not None  # both problems exist
    with pytest.raises(ValueError, match=r"DETERMINISM_VIOLATION.*nicht fortsetzbar") as caught:
        manager.resume_series(tmp_path, "legviol", play_override=lambda *_a: {})  # type: ignore[arg-type,return-value]
    assert "Spielschlüssel-Version" not in str(caught.value)
    view = manager.get_series(tmp_path, "legviol")
    assert view is not None and view["resumable"] is False
    guard = view["determinism_guard"]
    assert isinstance(guard, dict) and guard["violation"] is True
    with pytest.raises(ValueError, match=r"neue Serie starten") as other:
        manager.resume_series(tmp_path, "legclean", play_override=lambda *_a: {})  # type: ignore[arg-type,return-value]
    assert "DETERMINISM_VIOLATION" not in str(other.value)


@pytest.mark.parametrize("pool_switch", [None, "1"])
def test_a_series_recorded_with_the_old_key_version_is_not_resumable_and_not_a_violation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pool_switch: str | None
) -> None:
    """S1 Rest: the manifest of main before the key version has no ``game_key_schema`` field."""
    from commander_lab.studio import paired_series, series_record

    if pool_switch is None:
        monkeypatch.setenv("COMMANDER_LAB_STUDIO_SERIES_POOL", "0")
    else:
        monkeypatch.setenv("COMMANDER_LAB_STUDIO_SERIES_POOL", pool_switch)
    manager = paired_series.PairedSeriesManager()
    _stored_series_with_journal(tmp_path, "oldkey", violation=False)
    path = series_record.series_folder(tmp_path, "oldkey") / "manifest.json"
    legacy = json.loads(path.read_text(encoding="utf-8"))
    del legacy["game_key_schema"]  # the old writer did not know the field
    path.write_text(json.dumps(legacy), encoding="utf-8")
    journal = path.with_name("journal.jsonl")
    before = journal.read_bytes()
    view = manager.get_series(tmp_path, "oldkey")
    assert view is not None and view["resumable"] is False
    guard = view["determinism_guard"]
    assert isinstance(guard, dict) and guard["violation"] is False  # read as recorded
    with pytest.raises(ValueError, match=r"neue Serie starten.*nicht fortsetzbar") as caught:
        manager.resume_series(tmp_path, "oldkey", play_override=lambda *_a: {})  # type: ignore[arg-type,return-value]
    assert "DETERMINISM_VIOLATION" not in str(caught.value)
    assert manager.get_job("oldkey") is None and journal.read_bytes() == before


# --- S1 (#1660): table/table_hash forwarding + load_exposures violation/foreign filtering -------


def test_parallel_window_player_forwards_table_and_table_hash_to_tasks_and_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """S1 (#1660): table and table_hash reach plan_task (into game_key) and manifest.json."""
    table_spec_dict: dict[str, object] = {
        "schema": "studio-table-spec-1",
        "seats": 3,
        "opponents": [OPP1, OPP2],
        "seat_policy": "rotate",
    }
    th = "e" * 64
    with_dir = tmp_path / "with_table"
    with_dir.mkdir()
    pool_with_table = _FakePool(_ScriptedPlayer(tmp_path / "p1", _variant_sweeps))
    player_with = _pool_player(
        with_dir,
        pool_with_table,
        monkeypatch,
        series_id="tbl-yes",
        table=table_spec_dict,
        table_hash=th,
    )
    # P3: mutating caller's nested table list after construction must not affect tasks/manifest
    cast_opps = table_spec_dict["opponents"]
    assert isinstance(cast_opps, list)
    cast_opps.append("deck/mutated")
    expected_table: dict[str, object] = {
        "schema": "studio-table-spec-1",
        "seats": 3,
        "opponents": [OPP1, OPP2],
        "seat_policy": "rotate",
    }
    player_with("base", 1, 0)
    assert pool_with_table.runs and pool_with_table.runs[0]
    for task in pool_with_table.runs[0]:
        assert task.table == expected_table
        assert task.table_hash == th
    assert pool_with_table.record is not None
    manifest = json.loads(pool_with_table.record.manifest_path.read_text(encoding="utf-8"))
    assert manifest["table"] == expected_table
    assert manifest["table_hash"] == th

    # Without table, game_key must differ (proving table entered game_key via plan_task)
    without_dir = tmp_path / "without_table"
    without_dir.mkdir()
    pool_without = _FakePool(_ScriptedPlayer(tmp_path / "p2", _variant_sweeps))
    player_without = _pool_player(
        without_dir,
        pool_without,
        monkeypatch,
        series_id="tbl-no",
    )
    player_without("base", 1, 0)
    assert pool_with_table.runs[0][0].game_key != pool_without.runs[0][0].game_key


def test_paired_series_forwards_table_and_preserves_legacy_resume_compat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """S1 (#1660): PairedSeriesJob forwards table/table_hash on start & resume; legacy series
    without top-level table/table_hash resume with None/None and never raise ManifestMismatch."""
    from commander_lab.studio import paired_series, series_record
    from commander_lab.studio.games import games_folder

    captured: list[tuple[object, object]] = []
    real_pwp = paired_comparison.parallel_window_player

    def spy_pwp(*args: object, **kwargs: object) -> paired_comparison.WindowPlayer:
        captured.append((kwargs.get("table"), kwargs.get("table_hash")))
        return real_pwp(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(paired_comparison, "parallel_window_player", spy_pwp)

    # 1. PairedSeriesJob with table & table_hash persists them and forwards to parallel_window_player
    table_obj: dict[str, object] = {"seats": 3, "opponents": [OPP1, OPP2]}
    th = "f" * 64
    scripted = _ScriptedPlayer(tmp_path / "s1", _variant_sweeps)
    job = paired_series.PairedSeriesJob(
        series_id="paired-new-tbl",
        data_folder=tmp_path,
        base_ref=BASE,
        variant_ref=VARIANT,
        base_deck=SimpleNamespace(deck_id=BASE),  # type: ignore[arg-type]
        variant_deck=SimpleNamespace(deck_id=VARIANT),  # type: ignore[arg-type]
        opponents=[SimpleNamespace(deck_id=OPP1), SimpleNamespace(deck_id=OPP2)],  # type: ignore[list-item]
        paths_by_deck_id={},
        pod_name="table",
        seeds=[1, 2],
        tested_seats=[0],
        budget_pairs=2,
        look_every_pairs=2,
        threshold_pp=0.0,
        play_override=scripted,
        table=table_obj,
        table_hash=th,
    )
    job.run()
    assert captured[-1] == (table_obj, th)
    persisted = json.loads(job.series_file().read_text(encoding="utf-8"))
    assert persisted["table"] == table_obj
    assert persisted["table_hash"] == th

    # 2. Legacy series on disk: experiment has table_hash, but NO top-level table/table_hash,
    #    and manifest.json was recorded with table=None, table_hash=None -> resume must NOT fail!
    legacy_id = "paired-legacy-res"
    gfolder = games_folder(tmp_path)
    deck_dir = gfolder / "paired_decks" / legacy_id
    deck_dir.mkdir(parents=True)
    snap_tpl = {
        "name": "TestDeck",
        "commander": {"commanders": ["Chulane, Teller of Tales"], "uses_partner": False},
        "cards": [{"oracle_name": "Forest", "quantity": 99, "zone": "main"}],
    }
    (deck_dir / "base-b.json").write_text(
        json.dumps({**snap_tpl, "deck_id": BASE}), encoding="utf-8"
    )
    (deck_dir / "variant-v.json").write_text(
        json.dumps({**snap_tpl, "deck_id": VARIANT}), encoding="utf-8"
    )
    opp_path = deck_dir / "opponent-0-repo-opp.json"
    opp_path.write_text(json.dumps({**snap_tpl, "deck_id": OPP1}), encoding="utf-8")
    raw_legacy = {
        "series_id": legacy_id,
        "status": "cancelled",
        "pod": "table",
        "opponent_ids": ["repo:opp"],
        "opponent_deck_ids": [OPP1],
        "seed_plan": {"first_seed": 1, "seeds_planned": 2, "player_count": 2},
        "tested_seats": [0],
        "budget_pairs": 2,
        "look_every_pairs": 2,
        "threshold_pp": 0.0,
        "significance_level": 0.05,
        # Legacy experiment block had table_hash while manifest.json had table=None, table_hash=None
        "experiment": {"experiment_id": "exp-1", "plan_sha": "p" * 64, "table_hash": th},
    }
    (gfolder / f"{legacy_id}.paired.json").write_text(json.dumps(raw_legacy), encoding="utf-8")
    series_record.SeriesRecord.open(
        tmp_path,
        legacy_id,
        games=[{"task_id": "base:1:0", "game_id": f"{legacy_id}-base-s1-t0", "game_key": "k" * 64}],
        table_hash=None,
        table=None,
    )
    manager = paired_series.PairedSeriesManager()
    resumed = manager.resume_series(
        tmp_path, legacy_id, play_override=_ScriptedPlayer(tmp_path / "s2", _variant_sweeps)
    )
    assert resumed.table is None
    assert resumed.table_hash is None
    # Wait briefly for background thread to finish
    import time as _time

    deadline = _time.monotonic() + 5.0
    while resumed.status in {"pending", "running"} and _time.monotonic() < deadline:
        _time.sleep(0.02)
    assert resumed.status == "completed"
    assert captured[-1] == (None, None)

    # 3. New series on disk with top-level table & table_hash resumes and forwards them
    new_res_id = "paired-new-res"
    new_deck_dir = gfolder / "paired_decks" / new_res_id
    new_deck_dir.mkdir(parents=True)
    (new_deck_dir / "base-b.json").write_text(
        json.dumps({**snap_tpl, "deck_id": BASE}), encoding="utf-8"
    )
    (new_deck_dir / "variant-v.json").write_text(
        json.dumps({**snap_tpl, "deck_id": VARIANT}), encoding="utf-8"
    )
    (new_deck_dir / "opponent-0-repo-opp.json").write_text(
        json.dumps({**snap_tpl, "deck_id": OPP1}), encoding="utf-8"
    )
    raw_new = {**raw_legacy, "series_id": new_res_id, "table": table_obj, "table_hash": th}
    (gfolder / f"{new_res_id}.paired.json").write_text(json.dumps(raw_new), encoding="utf-8")
    series_record.SeriesRecord.open(
        tmp_path,
        new_res_id,
        games=[
            {"task_id": "base:1:0", "game_id": f"{new_res_id}-base-s1-t0", "game_key": "k" * 64}
        ],
        table_hash=th,
        table=table_obj,
    )
    resumed_new = manager.resume_series(
        tmp_path, new_res_id, play_override=_ScriptedPlayer(tmp_path / "s3", _variant_sweeps)
    )
    assert resumed_new.table == table_obj
    assert resumed_new.table_hash == th
    deadline = _time.monotonic() + 5.0
    while resumed_new.status in {"pending", "running"} and _time.monotonic() < deadline:
        _time.sleep(0.02)
    assert resumed_new.status == "completed"
    assert captured[-1] == (table_obj, th)


def test_start_experiment_forwards_table_and_table_hash_to_start_series(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """S1 (#1660): experiments.start_experiment passes resolved table and table_hash to start_series."""
    from commander_lab.studio import experiments
    from commander_lab.studio import store as studio_store
    from commander_lab.studio.table_spec import PilotProfile, TableSpec

    resolved_table: dict[str, object] = {
        "schema": "studio-table-spec-1",
        "seats": 2,
        "opponents": ["precon-1"],
        "seat_policy": "rotate",
        "opponent_hashes": ["a" * 64],
        "pilot_fingerprint": "b" * 64,
    }
    resolved_hash = "c" * 64
    monkeypatch.setattr(
        experiments,
        "resolve_plan",
        lambda _s, _p: {
            "arms": [
                {"role": "base", "revision_id": "d@1", "deck_hash": "1" * 64},
                {"role": "variant", "revision_id": "d@2", "deck_hash": "2" * 64},
            ],
            "table": resolved_table,
            "table_hash": resolved_hash,
            "tested_seats": [0, 1],
            "seeds": {
                "first": 10,
                "last": 10,
                "count": 1,
                "rule": "consecutive",
                "starting_seat_rule": "seed % seats",
            },
        },
    )
    seen_settings: list[dict[str, object]] = []

    def fake_starter(settings: dict[str, object]) -> object:
        seen_settings.append(dict(settings))
        return SimpleNamespace(series_id="paired-exp-1", bridge_jar_sha256="d" * 64)

    plan = experiments.ExperimentPlan(
        question="Test table forwarding",
        question_kind="single_swap",
        deck_id="d",
        base=experiments.ArmRef(revision_id="d@1"),
        variants=[experiments.ArmRef(revision_id="d@2")],
        table=TableSpec(seats=2, opponents=["precon-1"], pilot=PilotProfile()),
        purpose="exploration",
        budget_pairs=2,
        look_every_pairs=2,
        first_seed=10,
    )
    db = studio_store.StudioStore.open(tmp_path)
    try:
        experiments.start_experiment(
            db,
            tmp_path,
            plan,
            start_series=fake_starter,  # type: ignore[arg-type]
        )
    finally:
        db.close()
    assert len(seen_settings) == 1
    assert seen_settings[0]["table"] == resolved_table
    assert seen_settings[0]["table_hash"] == resolved_hash


def test_load_exposures_excludes_foreign_and_violated_series_logs(tmp_path: Path) -> None:
    """S1 (#1660): load_exposures excludes foreign logs in a series dir and violated series in games/."""
    # 1. Series dir with manifest.json: foreign pair is excluded with warning
    sdir = tmp_path / "series_dir"
    sdir.mkdir()
    _write_log(sdir, "g-b-1", seed=1, decks=[BASE, OPP1, OPP2], winners=[1])
    _write_log(sdir, "g-v-1", seed=1, decks=[VARIANT, OPP1, OPP2], winners=[0])
    _write_log(sdir, "g-b-foreign", seed=2, decks=[BASE, OPP1, OPP2], winners=[1])
    _write_log(sdir, "g-v-foreign", seed=2, decks=[VARIANT, OPP1, OPP2], winners=[0])
    manifest = {
        "schema": "studio-series-manifest-1",
        "series_id": "s1",
        "table_hash": None,
        "table": None,
        "game_key_schema": "studio-game-key-2",
        "games": [
            {"task_id": "base:1:0", "game_id": "g-b-1", "game_key": "a" * 64},
            {"task_id": "variant:1:0", "game_id": "g-v-1", "game_key": "b" * 64},
        ],
    }
    (sdir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    res, report = _pair_logs(sdir, base_deck_id=BASE, variant_deck_id=VARIANT)
    assert res["pairs_completed"] == 1
    assert report["skipped_foreign"] == 2

    # 2. Games dir with series/s-viol having DETERMINISM_VIOLATION: pair excluded with warning
    gdir = tmp_path / "games_dir"
    gdir.mkdir()
    _write_log(gdir, "gv-b-1", seed=1, decks=[BASE, OPP1, OPP2], winners=[1])
    _write_log(gdir, "gv-v-1", seed=1, decks=[VARIANT, OPP1, OPP2], winners=[0])
    viol_folder = gdir / "series" / "s-viol"
    viol_folder.mkdir(parents=True)
    key = "d" * 64
    (viol_folder / "manifest.json").write_text(
        json.dumps(
            {
                "schema": "studio-series-manifest-1",
                "series_id": "s-viol",
                "table_hash": None,
                "table": None,
                "game_key_schema": "studio-game-key-2",
                "games": [
                    {"task_id": "base:1:0", "game_id": "gv-b-1", "game_key": key},
                    {"task_id": "variant:1:0", "game_id": "gv-v-1", "game_key": key},
                ],
            }
        ),
        encoding="utf-8",
    )
    (viol_folder / "journal.jsonl").write_text(
        json.dumps(
            {
                "game_id": "gv-b-1",
                "game_key": key,
                "status": "finished",
                "semantic_transcript_sha256": "1" * 64,
            }
        )
        + "\n"
        + json.dumps(
            {
                "game_id": "gv-v-1",
                "game_key": key,
                "status": "finished",
                "semantic_transcript_sha256": "2" * 64,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    viol_res, viol_report = _pair_logs(gdir, base_deck_id=BASE, variant_deck_id=VARIANT)
    assert viol_res["status"] == "NO_PAIRS"
    assert viol_res["pairs_completed"] == 0
    assert viol_report["skipped_determinism_violation"] == 2


# --- the planned looks as a read-only observer (#1828 Paket 3) -----------------------------


def _even_split(arm: str, seed: int, seat: int) -> int:
    """The variant wins the even seeds, the base the odd ones: every pair is discordant."""
    variant_won = seed % 2 == 0
    return seat if (arm == "variant") == variant_won else (seat + 1) % 3


def _series_with_observer(
    folder: Path,
    on_look: Callable[[paired_comparison.LookSnapshot], None] | None,
    *,
    winner: Callable[[str, int, int], int] = _variant_sweeps,
    fail: Callable[[str, int, int], str | None] | None = None,
    budget: int = 40,
    look_every: int = 10,
    max_censored_share: float = 0.05,
) -> paired_comparison.PairedComparison:
    return run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, budget + 1)),
        tested_seats=[0],
        budget_pairs=budget,
        look_every_pairs=look_every,
        max_censored_share=max_censored_share,
        play=_ScriptedPlayer(folder, winner, fail),
        execution={"series_id": "observer-test"},
        on_look=on_look,
    )


def test_on_look_is_called_once_per_planned_look_with_the_look_level(tmp_path: Path) -> None:
    from commander_lab.engine.rules.full_game_comparison import (
        sequential_look_alphas,
        sequential_look_seed_counts,
    )

    seen: list[paired_comparison.LookSnapshot] = []
    result = _series_with_observer(tmp_path, seen.append, winner=_even_split)
    counts = sequential_look_seed_counts(40, 10)
    alphas = sequential_look_alphas(0.05, counts)
    assert list(counts) == [10, 20, 30, 40] and len(seen) == 4
    assert [look["look_index"] for look in seen] == [1, 2, 3, 4]
    assert [look["pairs_attempted"] for look in seen] == [10, 20, 30, 40]
    assert [look["pairs_completed"] for look in seen] == [10, 20, 30, 40]
    assert all(look["looks_planned"] == 4 for look in seen)
    assert [look["looks_used"] for look in seen] == [1, 2, 3, 4]
    # the level of a look is its own spent level, never the plain 0.05
    assert [look["look_alpha"] for look in seen] == list(alphas)
    assert [look["decision_alpha"] for look in seen] == [round(a, 6) for a in alphas]
    assert [look["decision_level_pct"] for look in seen] == [
        round((1.0 - a) * 100.0, 4) for a in alphas
    ]
    assert seen[0]["look_alpha"] < seen[-1]["look_alpha"] < 0.05
    # an even split decides nothing at any look, and every look says it is not the series result
    assert not any(look["look_decides"] for look in seen)
    assert all(look["stop_reason"] == "LOOK_INTERIM" for look in seen)
    assert all(look["censoring_blocker"] is None for look in seen)
    assert result["status"] == "NOT_DECIDED" and result["looks_used"] == 4


def test_look_snapshot_counts_by_hand_for_the_clear_sweep(tmp_path: Path) -> None:
    seen: list[paired_comparison.LookSnapshot] = []
    result = _series_with_observer(tmp_path, seen.append)
    # the sweep stops at look 2 (see test_clear_sweep_stops_at_the_second_look)
    assert [look["look_index"] for look in seen] == [1, 2]
    first, second = seen
    # look 1: 10 pairs, all discordant for the variant: difference 1.0 each, sign test
    # p = 2 * 0.5**10 = 0.001953125 -> 0.001953; the zero-spread look has no t interval
    assert first["difference_pp"] == 100.0 and first["variant_only_wins"] == 10
    assert first["baseline_only_wins"] == 0 and first["tied_pairs"] == 0
    assert first["sign_test_p_value"] == 0.001953
    assert first["decision_ci_pp"] is None and first["look_decides"] is False
    assert first["status"] == "NOT_DECIDED" and first["answer"] is None
    # look 2: 20 pairs, p = 2 * 0.5**20 -> 0.000002; decides, series ends at this look
    assert second["pairs_completed"] == 20 and second["sign_test_p_value"] == 0.000002
    assert second["look_decides"] is True and second["answer"] == "ABOVE"
    # the observer's last look is the series result's own decision figures
    for key in ("difference_pp", "decision_level_pct", "sign_test_p_value", "pairs_completed"):
        assert second[key] == result[key]  # type: ignore[literal-required]


def test_look_snapshot_carries_the_series_censoring_not_the_single_look_defaults(
    tmp_path: Path,
) -> None:
    seen: list[paired_comparison.LookSnapshot] = []
    _series_with_observer(
        tmp_path,
        seen.append,
        fail=lambda arm, seed, seat: "EngineError" if (arm, seed) == ("variant", 3) else None,
        budget=10,
        look_every=5,
        max_censored_share=0.2,
    )
    first = seen[0]
    # five pairs attempted at look 1, one censored: 4 completed; _summarize alone says 0 censored
    assert first["pairs_attempted"] == 5 and first["pairs_completed"] == 4
    assert first["pairs_censored"] == 1 and first["games_failed_variant"] == 1
    assert first["games_failed_base"] == 0
    assert first["failure_classes"]["variant"] == {"EngineError": 1}
    assert first["pairs_played"] == 5


def test_a_look_that_would_decide_but_is_blocked_by_censoring_says_so(tmp_path: Path) -> None:
    seen: list[paired_comparison.LookSnapshot] = []
    result = _series_with_observer(
        tmp_path,
        seen.append,
        fail=lambda arm, seed, seat: "EngineError" if (arm, seed) == ("variant", 3) else None,
        budget=10,
        look_every=10,
    )
    (look,) = seen
    # 9 discordant pairs, p = 2 * 0.5**9 = 0.003906 < 0.05: the look has an answer, but 1 of 10
    # censored (10 % > 5 %) blocks it; the look is not a decision and names the blocker
    assert look["status"] == "DECIDED" and look["answer"] == "ABOVE"
    assert look["censoring_blocker"] is not None and look["look_decides"] is False
    assert result["status"] == "NOT_DECIDED" and result["stop_reason"] == look["censoring_blocker"]


def _result_bytes(result: paired_comparison.PairedComparison) -> bytes:
    return json.dumps(result, sort_keys=True, default=str).encode("utf-8")


def test_the_series_result_is_byte_identical_with_and_without_an_observer(tmp_path: Path) -> None:
    def mutating(look: paired_comparison.LookSnapshot) -> None:
        look["pairs"].clear()
        look["difference_pp"] = 999.0
        look["decision_ci_pp"] = [0.0, 0.0]
        look["seeds_completed"].append(12345)
        look["consistency_table"].clear()
        look["validity_block"].clear()
        look["warnings"].append("tampered")
        look["failure_classes"]["base"]["X"] = 7

    calls: list[int] = []

    def raising(look: paired_comparison.LookSnapshot) -> None:
        calls.append(look["look_index"])
        raise RuntimeError("observer failure")

    for name, winner, fail in (
        ("sweep", _variant_sweeps, None),
        ("even", _even_split, None),
        (
            "censored",
            _variant_sweeps,
            lambda arm, seed, seat: "EngineError" if (arm, seed) == ("variant", 3) else None,
        ),
    ):
        outputs = {}
        for label, observer in (("none", None), ("mutating", mutating), ("raising", raising)):
            folder = tmp_path / f"{name}-{label}"
            outputs[label] = _result_bytes(
                _series_with_observer(
                    folder, observer, winner=winner, fail=fail, max_censored_share=0.2
                )
            )
        assert outputs["none"] == outputs["mutating"] == outputs["raising"], name
    # the raising observer was still called at every look (the series did not stop calling it)
    assert calls[:2] == [1, 2] and 4 in calls


def test_the_observer_gets_a_copy_it_cannot_use_to_reach_the_series(tmp_path: Path) -> None:
    seen: list[paired_comparison.LookSnapshot] = []
    result = _series_with_observer(tmp_path, seen.append, winner=_even_split)
    assert len(seen) == 4
    # distinct objects per look, none of them the pair records of the finished result
    assert len({id(look["pairs"]) for look in seen}) == 4
    assert all(look["pairs"] is not result["pairs"] for look in seen)
    assert all(a is not b for look in seen for a in look["pairs"] for b in result["pairs"])
    # the first look still holds exactly its 10 pairs after the series went on to 40
    assert len(seen[0]["pairs"]) == 10 and len(result["pairs"]) == 40


def test_an_observer_that_raises_a_base_exception_is_not_swallowed(tmp_path: Path) -> None:
    def interrupt(_look: paired_comparison.LookSnapshot) -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        _series_with_observer(tmp_path, interrupt)


def test_an_observer_cannot_stop_the_series_with_the_cancellation_error(
    tmp_path: Path,
) -> None:
    from commander_lab.studio import paired_series

    def cancelling(_look: paired_comparison.LookSnapshot) -> None:
        raise paired_series.SeriesCancelledError("observer cancel")

    with_observer = _series_with_observer(tmp_path / "cancel", cancelling, winner=_even_split)
    without = _series_with_observer(tmp_path / "plain", None, winner=_even_split)
    assert _result_bytes(with_observer) == _result_bytes(without)


# --- measured spread band in planning (#1590) ---------------------------------------------


def test_measured_spread_band_keeps_conservative_plan_and_reports_per_table_size() -> None:
    from commander_lab.engine.rules.full_game_comparison import difference_quantiles, pairs_needed
    from commander_lab.studio import paired_series

    def expected_sample_stats(
        pairs: int, seats: int, sd_pair: float, deff: float
    ) -> tuple[float | None, int]:
        seeds = max(1, math.ceil(pairs / seats))
        if seeds < 2:
            det = None
        else:
            t95, t80 = difference_quantiles(seeds - 1)
            det = round((t95 + t80) * sd_pair / math.sqrt(pairs) * math.sqrt(deff) * 100.0, 1)
        effect = paired_series.PLANNING_REFERENCE_EFFECT_PP / 100.0
        n_base = pairs_needed(effect, sd_pair)
        while True:
            s = max(1, math.ceil(n_base / seats))
            q95, q80 = difference_quantiles(max(1, s - 1))
            if (q95 + q80) * sd_pair / math.sqrt(n_base) <= effect:
                break
            n_base += 1
        return det, math.ceil(n_base * deff)

    # 4 seats: conservative 0.63 planning stays identical; measured band covers 6 samples
    plan4 = paired_series.planned_detectable_difference_pp(40, 4, 4)
    assert (plan4["detectable_pp_low"], plan4["detectable_pp_high"]) == (31.3, 41.5)
    assert (plan4["pairs_needed_low"], plan4["pairs_needed_high"]) == (1254, 2195)
    assert plan4["assumptions"]["pair_sd"] == 0.63  # type: ignore[index]
    band4 = plan4["measured_spread_band"]
    assert isinstance(band4, dict)
    assert band4["available"] is True
    assert band4["table_size"] == 4
    assert band4["data_class"] == "SIMULATED_RESULT"
    assert band4["tier_list_weight"] == 0
    assert band4["is_planning_band_only"] is True
    assert band4["sd_pair_min"] == 0.2245 and band4["sd_pair_max"] == 0.6048
    samples4 = band4["samples"]
    assert isinstance(samples4, list) and len(samples4) == 6
    assert [s["n_of_N"] for s in samples4] == [
        "37/40",
        "80/80",
        "20/20",
        "100/100",
        "180/200",
        "100/100",
    ]
    assert [s["clusters"] for s in samples4] == [None, 20, 5, 25, 45, 25]
    assert [s["deff"] for s in samples4] == [1.0, 1.217, 0.478, 1.025, 0.992, 0.997]
    exp4 = [
        expected_sample_stats(40, 4, 0.329, 1.0),
        expected_sample_stats(40, 4, 0.4437, 1.217),
        expected_sample_stats(40, 4, 0.6048, 0.478),
        expected_sample_stats(40, 4, 0.2245, 1.025),
        expected_sample_stats(40, 4, 0.3069, 0.992),
        expected_sample_stats(40, 4, 0.4794, 0.997),
    ]
    assert [s["detectable_pp"] for s in samples4] == [d for d, _ in exp4]
    assert [s["pairs_needed"] for s in samples4] == [n for _, n in exp4]
    assert band4["detectable_pp_min"] == min(d for d, _ in exp4 if d is not None)
    assert band4["detectable_pp_max"] == max(d for d, _ in exp4 if d is not None)
    assert band4["pairs_needed_min"] == min(n for _, n in exp4)
    assert band4["pairs_needed_max"] == max(n for _, n in exp4)

    # 2, 5, 6 seats: each uses only its own cohort
    expected_single = {
        2: (20, 20, 10, 0.5104, 1.045),
        5: (25, 25, 5, 0.2000, 1.000),
        6: (30, 30, 5, 0.3651, 1.000),
    }
    for seats, (n, planned, clusters, sd_pair, deff) in expected_single.items():
        budget = max(20, seats * seats)
        plan = paired_series.planned_detectable_difference_pp(budget, seats, seats)
        assert plan["assumptions"]["pair_sd"] == paired_series.planning_pair_sd(seats)  # type: ignore[index]
        band = plan["measured_spread_band"]
        assert isinstance(band, dict) and band["available"] is True
        assert band["table_size"] == seats
        assert band["data_class"] == "SIMULATED_RESULT"
        assert band["sd_pair_min"] == band["sd_pair_max"] == sd_pair
        det, need = expected_sample_stats(budget, seats, sd_pair, deff)
        assert band["detectable_pp_min"] == band["detectable_pp_max"] == det
        assert band["pairs_needed_min"] == band["pairs_needed_max"] == need
        row = band["samples"][0]  # type: ignore[index]
        assert (row["pairs"], row["planned"], row["clusters"], row["deff"]) == (
            n,
            planned,
            clusters,
            deff,
        )

    # 3, 7, 8 seats: no measured pair spread -> UNKNOWN
    for seats in (3, 7, 8):
        plan = paired_series.planned_detectable_difference_pp(max(9, seats * seats), seats, seats)
        band = plan["measured_spread_band"]
        assert band == {
            "available": False,
            "table_size": seats,
            "data_class": "UNKNOWN",
            "reason": "keine gemessene Paar-Streuung für diese Tischgröße (n = 0 Paare, UNKNOWN)",
        }

    # single seed: detectable_pp stays None, pairs_needed is still computed
    one_seed = paired_series.planned_detectable_difference_pp(4, 4, 4)
    band_one = one_seed["measured_spread_band"]
    assert isinstance(band_one, dict)
    assert band_one["detectable_pp_min"] is None and band_one["detectable_pp_max"] is None
    assert band_one["pairs_needed_min"] == band4["pairs_needed_min"]
    assert band_one["pairs_needed_max"] == band4["pairs_needed_max"]


def test_paired_js_renders_measured_spread_band_as_fourth_line() -> None:
    import shutil
    import subprocess

    from commander_lab.studio import paired_series

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    static_dir = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"
    p4 = paired_series.planned_detectable_difference_pp(40, 4, 4)
    p5 = paired_series.planned_detectable_difference_pp(25, 5, 5)
    p7 = paired_series.planned_detectable_difference_pp(49, 7, 7)
    p_one = paired_series.planned_detectable_difference_pp(4, 4, 4)
    p_legacy = {k: v for k, v in p4.items() if k != "measured_spread_band"}
    script = (
        "const StudioUI = {num: (v, d = 0) => Number(v).toLocaleString('de-DE', "
        "{minimumFractionDigits: d, maximumFractionDigits: d})};\n"
        + (static_dir / "paired.js").read_text(encoding="utf-8")
        + "\nprocess.stdout.write(JSON.stringify({"
        + f"four: planPairedLines({json.dumps(p4)}, 0),"
        + f"five: planPairedLines({json.dumps(p5)}, 0),"
        + f"seven: planPairedLines({json.dumps(p7)}, 0),"
        + f"one: planPairedLines({json.dumps(p_one)}, 0),"
        + f"legacy: planPairedLines({json.dumps(p_legacy)}, 0)"
        + "}));\n"
    )
    done = subprocess.run(
        [node, "-"], input=script, capture_output=True, text=True, check=True, timeout=30
    )
    out = json.loads(done.stdout)
    assert len(out["four"]) == 4 and out["four"][:3] == out["legacy"]
    line4 = out["four"][3]
    assert "SIMULATED_RESULT" in line4
    assert "37/40" in line4 and "80/80" in line4 and "20/20" in line4
    assert "100/100" in line4 and "180/200" in line4
    assert (
        "ungeclustert" in line4
        and "k = 20 Seed-Cluster" in line4
        and "k = 5 Seed-Cluster" in line4
        and "k = 25 Seed-Cluster" in line4
        and "k = 45 Seed-Cluster" in line4
    )
    assert "DEFF" in line4 and "0,2245\u20130,6048" in line4
    assert "kein Garantiewert, ersetzt nicht den konservativen Planungswert" in line4
    assert len(out["five"]) == 4 and "0,2000" in out["five"][3] and "25/25" in out["five"][3]
    assert len(out["seven"]) == 4
    assert (
        out["seven"][3] == "Gemessene Paar-Streuung: unbekannt (n = 0 Paare für diese Tischgröße)."
    )
    assert len(out["one"]) == 4 and "unbekannt (nur ein Seed)" in out["one"][3]
    assert len(out["legacy"]) == 3


@pytest.mark.parametrize(
    ("seeds", "seats", "seed_p", "pair_p", "status"),
    [
        (5, 3, 0.0625, 0.000061, "NOT_DECIDED"),
        (8, 2, 0.0078125, 0.000031, "DECIDED"),
    ],
)
def test_seed_sign_evidence_survives_look_and_result(
    tmp_path: Path, seeds: int, seats: int, seed_p: float, pair_p: float, status: str
) -> None:
    from commander_lab.studio.paired_series import look_interim_view

    views = []
    result = run_comparison_series(
        base_deck_id=BASE,
        variant_deck_id=VARIANT,
        seeds=list(range(1, seeds + 1)),
        tested_seats=list(range(seats)),
        budget_pairs=seeds * seats,
        look_every_pairs=seeds,
        play=_ScriptedPlayer(tmp_path, _variant_sweeps),
        on_look=lambda snap: views.append(
            look_interim_view(snap, budget_pairs=seeds * seats, observed_at="test")
        ),
    )
    assert result["status"] == status
    for report in (result, views[-1]):
        assert report["decision_ci_pp"] is None
        assert report["sign_test_p_value"] == pair_p
        assert report["seed_sign_test"] == {
            "discordant": seeds,
            "completed": seeds,
            "p_value": seed_p,
        }


def test_build_verdict_does_not_leak_unclustered_sign_p_when_se_is_none() -> None:
    """1 seed with 4 rotated seats has no cluster SE: never leak pair-level sign_p (0.125)."""
    from commander_lab.engine.rules.full_game_comparison import sign_test_p_value

    pairs = [{"seed": 42, "seat": seat, "difference": 1.0, "opponents": []} for seat in range(4)]
    assert sign_test_p_value(4, 0) == pytest.approx(0.125)
    verdict = paired_comparison.build_verdict(
        pairs,  # type: ignore[arg-type]
        budget_pairs=4,
        difference_pp=100.0,
        difference_ci95_pp=None,
        decision_ci_pp=None,
        detectable_difference_pp=None,
        standard_error=None,
        alpha=0.05,
    )
    assert verdict["key"] == "NOT_DECIDABLE"
    assert verdict["p_value"] == 1.0
