"""EFF-21 (#1975): placement (finishing-order) analysis of simulated games.

Pure unit tests (no JVM): scripted frame sequences and scripted Studio game
logs drive ``placement_analysis`` so the extraction, the scores, the fail-closed
unknowns and the placement/win concordance can be checked by hand. All data is
synthetic.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from commander_lab.engine.rules.full_game_comparison import finishing_scores
from commander_lab.studio.card_outcomes import game_exposures
from commander_lab.studio.placement_analysis import (
    ArmPlacementGame,
    GamePlacement,
    PlacementUnknown,
    arm_game_from_log,
    placement_concordance,
    placement_from_frames,
    placement_from_journal_summary,
    placement_from_log,
    summarize_arm_games,
)

BASE = "deck/base"
VARIANT = "deck/variant"
OPP1 = "deck/opp1"
OPP2 = "deck/opp2"
OPP3 = "deck/opp3"


def _frame(
    number: int,
    *,
    lost: set[int],
    won: set[int] | None = None,
    seats: int = 4,
    turn: int | None = None,
) -> dict[str, object]:
    return {
        "kind": "frame",
        "n": number,
        "turn": number if turn is None else turn,
        "players": [
            {"seat": seat, "lost": seat in lost, "won": seat in (won or set())}
            for seat in range(seats)
        ],
    }


def _by_seat(result: GamePlacement) -> dict[int, float]:
    return {row.seat: row.score for row in result.seats}


# --- extraction from frames -------------------------------------------------------------


def test_extraction_ranks_by_first_lost_flip() -> None:
    # seat 2 out in frame 2, seat 0 in frame 4, seat 3 in frame 6, seat 1 wins.
    frames = [
        _frame(1, lost=set()),
        _frame(2, lost={2}),
        _frame(3, lost={2}),
        _frame(4, lost={2, 0}),
        _frame(5, lost={2, 0}),
        _frame(6, lost={2, 0, 3}, won={1}),
    ]
    result = placement_from_frames(frames, game_id="g1", winner_seats=[1])
    assert isinstance(result, GamePlacement)
    assert result.player_count == 4 and result.frames == 6
    assert _by_seat(result) == {0: 1 / 3, 1: 1.0, 2: 0.0, 3: 2 / 3}
    rows = {row.seat: row for row in result.seats}
    assert rows[1].outcome == "won" and rows[1].rank == 1.0 and not rows[1].tied
    assert rows[2].elimination_frame == 2 and rows[2].elimination_turn == 2
    assert rows[0].elimination_frame == 4 and rows[3].elimination_frame == 6
    assert rows[1].elimination_frame is None


def test_same_frame_flip_is_a_tie_not_a_seat_order() -> None:
    # seats 0 and 2 flip in the same frame: the log does not order them, so
    # they share the average of ranks 3 and 4 -- never seat-number order.
    frames = [_frame(1, lost=set()), _frame(2, lost={0, 2}), _frame(3, lost={0, 2, 3}, won={1})]
    result = placement_from_frames(frames, winner_seats=[1])
    assert isinstance(result, GamePlacement)
    rows = {row.seat: row for row in result.seats}
    assert rows[0].rank == rows[2].rank == 3.5
    assert rows[0].tied and rows[2].tied
    assert rows[0].score == rows[2].score == (4 - 3.5) / 3
    assert rows[3].rank == 2.0 and not rows[3].tied


def test_scores_match_the_875_finishing_scores_when_turns_are_distinct() -> None:
    # The same game as outcomes with distinct lost_on_turn values must give the
    # same scores as the batch comparison's finishing_scores (#875).
    frames = [
        _frame(1, lost=set(), turn=3),
        _frame(2, lost={2}, turn=5),
        _frame(3, lost={2, 0}, turn=8),
        _frame(4, lost={2, 0, 3}, won={1}, turn=9),
    ]
    result = placement_from_frames(frames, winner_seats=[1])
    assert isinstance(result, GamePlacement)
    outcomes: list[dict[str, object]] = [
        {"seat": 0, "won": False, "lost": True, "lost_on_turn": 8},
        {"seat": 1, "won": True, "lost": False, "lost_on_turn": None},
        {"seat": 2, "won": False, "lost": True, "lost_on_turn": 5},
        {"seat": 3, "won": False, "lost": True, "lost_on_turn": 9},
    ]
    expected = finishing_scores(outcomes, 4)
    assert _by_seat(result) == {seat: expected[seat] for seat in range(4)}


def test_winner_from_frames_when_no_result_winner_set() -> None:
    frames = [_frame(1, lost=set()), _frame(2, lost={0, 2, 3}, won=set())]
    result = placement_from_frames(frames)
    assert isinstance(result, GamePlacement)
    rows = {row.seat: row for row in result.seats}
    assert rows[1].outcome == "won"  # the one seat that never lost


def test_neither_seat_shares_the_middle_ranks() -> None:
    # seat 3 neither won nor lost (the game ended by a win effect): it shares
    # the averaged ranks between the winner and the losers, as in #875.
    frames = [_frame(1, lost=set()), _frame(2, lost={2}), _frame(3, lost={2, 0}, won={1})]
    result = placement_from_frames(frames, winner_seats=[1])
    assert isinstance(result, GamePlacement)
    rows = {row.seat: row for row in result.seats}
    assert rows[3].outcome == "neither" and rows[3].rank == 2.0
    assert rows[0].rank == 3.0 and rows[2].rank == 4.0


def test_draw_has_no_winner_and_no_unknown() -> None:
    frames = [_frame(1, lost=set()), _frame(2, lost={2})]
    result = placement_from_frames(frames, winner_seats=[])
    assert isinstance(result, GamePlacement)
    rows = {row.seat: row for row in result.seats}
    assert all(row.outcome != "won" for row in rows.values())
    assert rows[2].rank == 4.0
    assert rows[0].rank == rows[1].rank == rows[3].rank == 2.0


@pytest.mark.parametrize(
    ("frames", "kwargs", "reason"),
    [
        ([], {}, "no_frames"),
        ([{"kind": "frame", "n": 1, "players": []}], {}, "no_frames"),
        ([_frame(1, lost=set(), seats=1)], {"winner_seats": [0]}, "too_few_players"),
        (
            [_frame(1, lost=set()), _frame(2, lost={0}, seats=3)],
            {"winner_seats": [1]},
            "seat_set_changed",
        ),
        (
            [_frame(1, lost=set()), _frame(2, lost={0, 2})],
            {"winner_seats": [0]},
            "winner_contradicts_frames",
        ),
        (
            [_frame(1, lost=set()), _frame(2, lost={0})],
            {},
            "winner_not_recorded",
        ),
    ],
)
def test_extraction_fail_closed(
    frames: list[dict[str, object]], kwargs: dict[str, object], reason: str
) -> None:
    result = placement_from_frames(frames, **kwargs)  # type: ignore[arg-type]
    assert isinstance(result, PlacementUnknown)
    assert result.reason == reason


def test_missing_lost_flag_is_unknown_not_a_guess() -> None:
    frame = _frame(1, lost=set())
    for row in frame["players"]:  # type: ignore[attr-defined]
        del row["lost"]
    result = placement_from_frames([frame], winner_seats=[1])
    assert isinstance(result, PlacementUnknown)
    assert result.reason == "lost_flag_missing"


# --- the journal boundary (the honesty pin) ----------------------------------------------


def test_journal_summary_never_yields_an_order() -> None:
    # Journal summaries carry status, failure class and the transcript hash --
    # no elimination order. Whatever winner or seats a summary names, the
    # answer stays unknown; an implementation that derived the order from the
    # seat numbers (or the named winner) would return scores here and fail.
    summaries: list[dict[str, object]] = [
        {
            "game_id": "a",
            "status": "finished",
            "winner_seats": [0],
            "semantic_transcript_sha256": "x" * 64,
        },
        {
            "game_id": "b",
            "status": "finished",
            "winner_seats": [3],
            "semantic_transcript_sha256": "y" * 64,
        },
        {"game_id": "c", "status": "finished"},
        {"game_id": "d", "status": "failed", "failure_class": "engine"},
    ]
    assert len(summaries) == 4
    for summary in summaries:
        result = placement_from_journal_summary(summary)
        assert isinstance(result, PlacementUnknown)
        assert result.reason == "journal_records_no_elimination_order"
        assert result.game_id == summary["game_id"]


# --- reading real logs -------------------------------------------------------------------


def _write_log(
    folder: Path,
    game_id: str,
    *,
    decks: list[str],
    frames: list[dict[str, object]],
    winners: list[int] | None,
    seed: int | None = 7,
    status: str | None = "finished",
    data_class: str | None = None,
    pack: bool = False,
) -> Path:
    header: dict[str, object] = {
        "kind": "header",
        "schema": "studio-game-log-1",
        "game_id": game_id,
        "seed": seed,
        "engine_commit": "a" * 40,
        "pilot": "Pilot 1.0.0",
        "decision_policy": "policy-1",
        "seats": [
            {"seat": seat, "deck_id": deck, "commanders": [f"Cmd {seat}"]}
            for seat, deck in enumerate(decks)
        ],
    }
    if data_class is not None:
        header["data_class"] = data_class
    lines: list[dict[str, object]] = [header, *frames]
    if status is not None:
        result: dict[str, object] = {"kind": "result", "status": status}
        if winners is not None:
            result["winner_seats"] = winners
        lines.append(result)
    folder.mkdir(parents=True, exist_ok=True)
    raw = "".join(json.dumps(line) + "\n" for line in lines).encode("utf-8")
    if pack:
        path = folder / f"{game_id}.jsonl.gz"
        path.write_bytes(gzip.compress(raw))
    else:
        path = folder / f"{game_id}.jsonl"
        path.write_bytes(raw)
    return path


def _game_frames(order: list[int], *, seats: int = 4) -> list[dict[str, object]]:
    """Frames of a game whose seats are eliminated in ``order`` (winner = the rest)."""
    frames = [_frame(1, lost=set(), seats=seats)]
    lost: set[int] = set()
    for number, seat in enumerate(order, start=2):
        lost = lost | {seat}
        frames.append(_frame(number, lost=set(lost), seats=seats))
    return frames


def test_log_roundtrip_plain_and_packed(tmp_path: Path) -> None:
    frames = _game_frames([2, 0, 3])
    for pack in (False, True):
        path = _write_log(
            tmp_path,
            f"g{pack}",
            decks=[BASE, OPP1, OPP2, OPP3],
            frames=frames,
            winners=[1],
            pack=pack,
        )
        result = placement_from_log(path)
        assert isinstance(result, GamePlacement)
        assert result.game_id == f"g{pack}"
        assert _by_seat(result) == {0: 1 / 3, 1: 1.0, 2: 0.0, 3: 2 / 3}


def test_log_without_frames_is_unknown(tmp_path: Path) -> None:
    path = _write_log(tmp_path, "bare", decks=[BASE, OPP1], frames=[], winners=[0])
    result = placement_from_log(path)
    assert isinstance(result, PlacementUnknown) and result.reason == "no_frames"


def test_unfinished_and_played_logs_are_unknown(tmp_path: Path) -> None:
    frames = _game_frames([2, 0, 3])
    unfinished = _write_log(
        tmp_path,
        "open",
        decks=[BASE, OPP1, OPP2, OPP3],
        frames=frames,
        winners=None,
        status=None,
    )
    result = placement_from_log(unfinished)
    assert isinstance(result, PlacementUnknown) and result.reason == "game_not_finished"

    played = _write_log(
        tmp_path,
        "played",
        decks=[BASE, OPP1, OPP2, OPP3],
        frames=frames,
        winners=[1],
        data_class="PLAYED_GAME",
    )
    result = placement_from_log(played)
    assert isinstance(result, PlacementUnknown) and result.reason == "cohort_not_simulated"


def test_corrupt_log_is_unknown(tmp_path: Path) -> None:
    path = tmp_path / "broken.jsonl"
    path.write_bytes(b"{not json\n")
    result = placement_from_log(path)
    assert isinstance(result, PlacementUnknown) and result.reason == "log_unreadable"


# --- arms and concordance ------------------------------------------------------------------


def _arm_logs(folder: Path) -> None:
    """Four pairs: concordant, discordant, tied, and one with an unknown placement.

    The tested deck sits at seat 0 in every game; the opponents fill seats 1-3.
    Pair keys are (seed, seat, opponents) -- the same table for both arms.
    """
    decks = [BASE, OPP1, OPP2, OPP3]
    variant_decks = [VARIANT, OPP1, OPP2, OPP3]
    # seed 11: base is eliminated first (score 0) and loses; variant wins. Concordant.
    _write_log(folder, "b11", decks=decks, frames=_game_frames([0, 2, 3]), winners=[1], seed=11)
    _write_log(
        folder, "v11", decks=variant_decks, frames=_game_frames([2, 3, 1]), winners=[0], seed=11
    )
    # seed 12 (discordant): the base game ends as a draw with no recorded
    # winner; the base seat is the one seat that never lost, so it takes rank 1
    # (score 1.0) with win credit 0.0. The variant seat co-wins its game
    # (credit 0.5) but shares the top ranks (score 2.5/3). The placement
    # difference is negative, the win difference positive: discordant.
    _write_log(folder, "b12", decks=decks, frames=_game_frames([1, 2, 3]), winners=[], seed=12)
    _write_log(
        folder, "v12", decks=variant_decks, frames=_game_frames([2, 3]), winners=[0, 1], seed=12
    )
    # seed 13: identical finishing position (both second) and identical credit
    # (both lose): tied.
    _write_log(folder, "b13", decks=decks, frames=_game_frames([2, 0, 3]), winners=[1], seed=13)
    _write_log(
        folder, "v13", decks=variant_decks, frames=_game_frames([2, 0, 3]), winners=[1], seed=13
    )
    # seed 14: the variant log has no frames (a header/result-only log): the
    # pair is unknown, counted, never dropped or scored.
    _write_log(folder, "b14", decks=decks, frames=_game_frames([2, 0, 3]), winners=[1], seed=14)
    _write_log(folder, "v14", decks=variant_decks, frames=[], winners=[1], seed=14)


def test_arm_games_and_concordance(tmp_path: Path) -> None:
    _arm_logs(tmp_path)
    games = []
    for game_id in ("b11", "v11", "b12", "v12", "b13", "v13", "b14", "v14"):
        arm = "base" if game_id.startswith("b") else "variant"
        deck = BASE if arm == "base" else VARIANT
        found = arm_game_from_log(tmp_path / f"{game_id}.jsonl", arm=arm, deck_id=deck)
        assert found is not None
        games.append(found)
    by_id = {game.game_id: game for game in games}
    assert by_id["b11"].placement_score == 0.0 and by_id["b11"].win_credit == 0.0
    assert by_id["v11"].placement_score == 1.0 and by_id["v11"].win_credit == 1.0
    assert by_id["b12"].placement_score == 1.0 and by_id["b12"].win_credit == 0.0
    assert by_id["v12"].placement_score == 2.5 / 3 and by_id["v12"].win_credit == 0.5
    assert by_id["v14"].placement_score is None
    assert by_id["v14"].unknown_reason == "no_frames"

    report = placement_concordance(games, base_arm="base", variant_arm="variant")
    assert report.pairs == 4
    assert report.concordant == 1 and report.discordant == 1 and report.tied == 1
    assert report.unknown_pairs == 1
    assert report.rate == 0.5
    assert report.unpaired_base == 0 and report.unpaired_variant == 0
    base = report.arms["base"]
    assert base.games == 4 and base.scored == 4 and base.unknown == 0
    assert base.mean_placement_score == pytest.approx((0.0 + 1.0 + 1 / 3 + 1 / 3) / 4)
    variant = report.arms["variant"]
    assert variant.scored == 3 and variant.unknown == 1
    assert variant.mean_placement_score == pytest.approx((1.0 + 2.5 / 3 + 1 / 3) / 3)


def test_arm_game_absent_deck_and_unfinished(tmp_path: Path) -> None:
    path = _write_log(
        tmp_path,
        "g",
        decks=[BASE, OPP1, OPP2, OPP3],
        frames=_game_frames([2, 0, 3]),
        winners=[1],
    )
    assert arm_game_from_log(path, arm="variant", deck_id=VARIANT) is None
    open_path = _write_log(
        tmp_path,
        "open",
        decks=[BASE, OPP1, OPP2, OPP3],
        frames=_game_frames([2]),
        winners=None,
        status=None,
    )
    assert game_exposures(open_path) is None
    assert arm_game_from_log(open_path, arm="base", deck_id=BASE) is None


def test_summarize_arm_games_counts_unknown_apart() -> None:
    records = [
        ArmPlacementGame("g1", "base", 1, 0, (OPP1,), 0.5, 0.0, None),
        ArmPlacementGame("g2", "base", 2, 0, (OPP1,), None, 1.0, "no_frames"),
        ArmPlacementGame("g3", "variant", 1, 0, (OPP1,), None, None, "no_frames"),
    ]
    summaries = summarize_arm_games(records)
    assert summaries["base"].games == 2 and summaries["base"].scored == 1
    assert summaries["base"].mean_placement_score == 0.5
    assert summaries["base"].mean_win_credit == 0.0
    # an arm with no scored game has no mean: unknown is never a 0
    assert summaries["variant"].mean_placement_score is None
    assert summaries["variant"].mean_win_credit is None
