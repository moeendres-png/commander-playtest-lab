"""Placement (finishing-order) analysis of simulated series games (EFF-21, #1975).

The binary win/loss outcome of a multiplayer game throws away the elimination
order: a deck that finishes second of six every game looks exactly like a deck
that is eliminated first every game. This module recovers the order from the
recorded game logs (``games.py``): every frame of a log carries one row per
player with its ``lost`` flag, so the first frame in which a seat's flag flips
to ``True`` is that seat's elimination point. From the order it computes the
normalised placement score ``S = (k - rank) / (k - 1)`` per seat (1.0 for the
winner, 0.0 for the first seat out) and, over a two-arm series, the concordance
between the placement differences and the win-credit differences of the paired
games.

The score formula and the tie convention mirror the batch comparison's
finishing scores (#875, ``full_game_comparison.finishing_scores``): winners
share the average of the top ranks, seats that neither won nor lost share the
averaged ranks between the winners and the losers, and losers with an equal
elimination point share the average of their ranks. The difference is the
ranking signal: #875 ranks losers by ``lost_on_turn`` in the batch outcomes,
this module ranks them by the first ``lost`` flip in the frame sequence, which
is the finer signal (two seats can lose in the same turn but in different
frames; two seats that flip in the same frame are tied here, because the log
does not order them).

Fail-closed, like everything that reads the logs: a seat set that changes
between frames, a missing ``lost`` flag, a winner that the frames show as
eliminated, an unfinished game, a log of another cohort than
``SIMULATED_RESULT`` or a game known only from its series journal entry all
give an explicit unknown with a reason, never a guessed order. The series
journal (``series_record.py``) records per game only its status, its failure
class and the hash of its semantic transcript -- no elimination order and no
per-seat outcome -- so a journal summary alone can never yield a placement;
:func:`placement_from_journal_summary` makes that boundary explicit instead of
letting a caller improvise one (for example from the seat numbers).

Descriptive only: the module computes scores and a concordance count. It
decides nothing, promotes nothing and changes no running measurement or
decision path; the placement score is a Stage-1 screening signal and the win
rate remains the final guardrail (EFF-21). The results are ``SIMULATED_RESULT``
analysis material: they feed analysis views only and never the tier list or any
strength rating (AGENTS.md section 1).
"""

from __future__ import annotations

import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .card_outcomes import _scan, game_exposures
from .games import COHORT_SIMULATED, LOG_SCHEMA, game_cohort

#: Why a placement is unknown. The strings are part of the analysis output:
#: an unknown is reported with its reason, never merged into a scored game.
REASON_NO_FRAMES = "no_frames"
REASON_TOO_FEW_PLAYERS = "too_few_players"
REASON_SEAT_SET_CHANGED = "seat_set_changed"
REASON_DUPLICATE_SEAT_ROW = "duplicate_seat_row"
REASON_LOST_FLAG_MISSING = "lost_flag_missing"
REASON_WINNER_NOT_RECORDED = "winner_not_recorded"
REASON_WINNER_CONTRADICTS_FRAMES = "winner_contradicts_frames"
REASON_LOG_UNREADABLE = "log_unreadable"
REASON_LOG_SCHEMA = "log_schema_not_studio_game_log"
REASON_COHORT_NOT_SIMULATED = "cohort_not_simulated"
REASON_GAME_NOT_FINISHED = "game_not_finished"
REASON_JOURNAL_NO_ORDER = "journal_records_no_elimination_order"


@dataclass(frozen=True)
class SeatPlacement:
    """One seat's finishing position in one game.

    ``rank`` is the averaged rank (1.0 is best; tied seats share the average of
    the ranks they span). ``elimination_frame`` is the ``n`` of the first frame
    whose row shows the seat as lost (``None`` unless the seat lost), and
    ``elimination_turn`` that frame's turn when the log names one.
    """

    seat: int
    outcome: Literal["won", "lost", "neither"]
    rank: float
    score: float
    elimination_frame: int | None
    elimination_turn: int | None
    tied: bool


@dataclass(frozen=True)
class GamePlacement:
    """The finishing order of one finished simulated game, per seat."""

    game_id: str
    player_count: int
    frames: int
    seats: tuple[SeatPlacement, ...]


@dataclass(frozen=True)
class PlacementUnknown:
    """No placement for a game, with the reason (see the ``REASON_*`` strings)."""

    game_id: str | None
    reason: str


type PlacementResult = GamePlacement | PlacementUnknown


def _rows(frame: Mapping[str, object]) -> list[Mapping[str, object]]:
    players = frame.get("players")
    if not isinstance(players, list):
        return []
    return [row for row in players if isinstance(row, Mapping)]


def _seat_of(row: Mapping[str, object]) -> int | None:
    seat = row.get("seat")
    return seat if type(seat) is int else None


def placement_from_frames(
    frames: Sequence[Mapping[str, object]],
    *,
    game_id: str | None = None,
    winner_seats: Sequence[int] | None = None,
) -> PlacementResult:
    """The finishing order of one game from its frame sequence.

    ``frames`` are the log's frame records in order; only frames that carry
    player rows take part. ``winner_seats`` is the winner set of the game's
    result record when the caller has one (an empty sequence is a recorded
    draw); without it the winners are read from the last frame's ``won``
    flags, with a single seat that never lost counting as the winner.
    Anything the frames do not settle gives a :class:`PlacementUnknown`.
    """
    considered: list[tuple[int, Mapping[str, object], list[Mapping[str, object]]]] = []
    for position, frame in enumerate(frames):
        rows = _rows(frame)
        if rows:
            considered.append((position, frame, rows))
    if not considered:
        return PlacementUnknown(game_id, REASON_NO_FRAMES)

    seats: list[int] = []
    for row in considered[0][2]:
        seat = _seat_of(row)
        if seat is None or seat in seats:
            return PlacementUnknown(game_id, REASON_DUPLICATE_SEAT_ROW)
        seats.append(seat)
    if len(seats) < 2:
        return PlacementUnknown(game_id, REASON_TOO_FEW_PLAYERS)
    seat_set = set(seats)

    elimination: dict[int, tuple[int, int | None, int | None]] = {}
    last_rows: dict[int, Mapping[str, object]] = {}
    for position, frame, rows in considered:
        frame_seats: set[int] = set()
        for row in rows:
            seat = _seat_of(row)
            if seat is None or seat in frame_seats:
                return PlacementUnknown(game_id, REASON_DUPLICATE_SEAT_ROW)
            frame_seats.add(seat)
            if "lost" not in row:
                return PlacementUnknown(game_id, REASON_LOST_FLAG_MISSING)
            last_rows[seat] = row
            if row.get("lost") is True and seat not in elimination:
                number = frame.get("n")
                turn = frame.get("turn")
                elimination[seat] = (
                    position,
                    number if type(number) is int else None,
                    turn if type(turn) is int else None,
                )
        if frame_seats != seat_set:
            return PlacementUnknown(game_id, REASON_SEAT_SET_CHANGED)

    if winner_seats is not None:
        winners = sorted(set(winner_seats))
        if any(seat not in seat_set or seat in elimination for seat in winners):
            return PlacementUnknown(game_id, REASON_WINNER_CONTRADICTS_FRAMES)
    else:
        winners = sorted(seat for seat in seats if last_rows[seat].get("won") is True)
        if any(seat in elimination for seat in winners):
            return PlacementUnknown(game_id, REASON_WINNER_CONTRADICTS_FRAMES)
        if not winners:
            standing = [seat for seat in seats if seat not in elimination]
            if len(standing) != 1:
                return PlacementUnknown(game_id, REASON_WINNER_NOT_RECORDED)
            winners = standing

    winner_set = set(winners)
    middle = [seat for seat in seats if seat not in winner_set and seat not in elimination]
    losers = sorted(elimination, key=lambda seat: elimination[seat][0], reverse=True)

    ranks: dict[int, float] = {}
    if winners:
        average = (1 + len(winners)) / 2
        for seat in winners:
            ranks[seat] = average
    if middle:
        average = len(winners) + (1 + len(middle)) / 2
        for seat in middle:
            ranks[seat] = average
    rank = len(winners) + len(middle) + 1
    index = 0
    while index < len(losers):
        end = index + 1
        while end < len(losers) and elimination[losers[end]][0] == elimination[losers[index]][0]:
            end += 1
        average = rank + (end - index - 1) / 2
        for seat in losers[index:end]:
            ranks[seat] = average
        rank += end - index
        index = end

    group_sizes: dict[float, int] = {}
    for value in ranks.values():
        group_sizes[value] = group_sizes.get(value, 0) + 1
    count = len(seats)
    placed: list[SeatPlacement] = []
    for seat in sorted(seats):
        seat_rank = ranks[seat]
        flip = elimination.get(seat)
        placed.append(
            SeatPlacement(
                seat=seat,
                outcome=(
                    "won" if seat in winner_set else "lost" if flip is not None else "neither"
                ),
                rank=seat_rank,
                score=(count - seat_rank) / (count - 1),
                elimination_frame=flip[1] if flip is not None else None,
                elimination_turn=flip[2] if flip is not None else None,
                tied=group_sizes[seat_rank] > 1,
            )
        )
    return GamePlacement(
        game_id=game_id or "",
        player_count=count,
        frames=len(considered),
        seats=tuple(placed),
    )


def placement_from_log(path: str | Path) -> PlacementResult:
    """The placement of one recorded game log (``.jsonl`` or packed ``.jsonl.gz``).

    The log is read with the same scanner the card outcomes use
    (``card_outcomes._scan`` with the fast path off, so every frame is read).
    Only a finished game of the ``SIMULATED_RESULT`` cohort has a placement;
    anything else is an unknown with its reason.
    """
    log_path = Path(path)
    game_id = log_path.name.split(".jsonl", 1)[0]
    try:
        header, result, frames = _scan(log_path, fast=False)
    except (OSError, EOFError, ValueError, zlib.error):
        return PlacementUnknown(game_id, REASON_LOG_UNREADABLE)
    if header is None or header.get("schema") != LOG_SCHEMA:
        return PlacementUnknown(game_id, REASON_LOG_SCHEMA)
    named = header.get("game_id")
    if isinstance(named, str) and named:
        game_id = named
    if game_cohort(header) != COHORT_SIMULATED:
        return PlacementUnknown(game_id, REASON_COHORT_NOT_SIMULATED)
    if result is None or result.get("status") != "finished":
        return PlacementUnknown(game_id, REASON_GAME_NOT_FINISHED)
    winners: list[int] | None = None
    raw_winners = result.get("winner_seats")
    if isinstance(raw_winners, list):
        if not all(type(seat) is int for seat in raw_winners):
            return PlacementUnknown(game_id, REASON_WINNER_NOT_RECORDED)
        winners = sorted(set(raw_winners))
    return placement_from_frames(frames, game_id=game_id, winner_seats=winners)


def placement_from_journal_summary(
    summary: Mapping[str, object], *, game_id: str | None = None
) -> PlacementUnknown:
    """A journal summary never yields a placement: the journal records no order.

    The series journal (``series_record.py``) stores per game only its status,
    its failure class and the hash of its semantic transcript. Neither an
    elimination order nor a per-seat outcome is in it, so the honest answer is
    always unknown -- in particular, no order is ever derived from the seat
    numbers or the winner a summary may name.
    """
    named = summary.get("game_id")
    resolved = game_id or (named if isinstance(named, str) and named else None)
    return PlacementUnknown(resolved, REASON_JOURNAL_NO_ORDER)


@dataclass(frozen=True)
class ArmPlacementGame:
    """One game of one arm: the tested seat's placement score and win credit.

    ``placement_score`` is ``None`` when the game's placement is unknown; the
    game is still listed, with ``unknown_reason``, never dropped silently.
    ``win_credit`` is the exposure's credit of the arm's deck at its tested
    seat (the lowest seat playing it, as everywhere in the Studio outcomes).
    """

    game_id: str
    arm: str
    seed: int | None
    seat: int
    opponents: tuple[str, ...]
    placement_score: float | None
    win_credit: float | None
    unknown_reason: str | None


def arm_game_from_log(path: str | Path, *, arm: str, deck_id: str) -> ArmPlacementGame | None:
    """One arm's view of one game log, or ``None`` when the deck has no exposure.

    The exposure (seed, seats, win credit) is read back from the log exactly as
    the paired comparison reads it (``card_outcomes.game_exposures``); a game
    without an exposure -- unfinished, of another cohort, or the deck not
    seated -- is not a game of this arm at all. The placement comes from
    :func:`placement_from_log`; an unknown placement keeps the game, with its
    reason.
    """
    exposure = game_exposures(path)
    if exposure is None:
        return None
    own = sorted(
        (row for row in exposure["seats"] if row["deck_id"] == deck_id),
        key=lambda row: row["seat"],
    )
    if not own:
        return None
    tested = own[0]
    opponents = tuple(
        row["deck_id"]
        for row in sorted(exposure["seats"], key=lambda r: r["seat"])
        if row["seat"] != tested["seat"]
    )
    placement = placement_from_log(path)
    score: float | None = None
    reason: str | None = None
    if isinstance(placement, GamePlacement):
        for seat_placement in placement.seats:
            if seat_placement.seat == tested["seat"]:
                score = seat_placement.score
                break
        if score is None:
            reason = REASON_SEAT_SET_CHANGED
    else:
        reason = placement.reason
    return ArmPlacementGame(
        game_id=exposure["game_id"],
        arm=arm,
        seed=exposure["seed"],
        seat=tested["seat"],
        opponents=opponents,
        placement_score=score,
        win_credit=tested["win_credit"],
        unknown_reason=reason,
    )


@dataclass(frozen=True)
class ArmPlacementSummary:
    """Per-arm means over the scored games; unscored games are counted apart."""

    arm: str
    games: int
    scored: int
    unknown: int
    mean_placement_score: float | None
    mean_win_credit: float | None


def summarize_arm_games(games: Sequence[ArmPlacementGame]) -> dict[str, ArmPlacementSummary]:
    """Mean placement score and mean win credit per arm, over scored games only.

    A mean over zero scored games is ``None``, never 0: unknown is not a score.
    """
    by_arm: dict[str, list[ArmPlacementGame]] = {}
    for game in games:
        by_arm.setdefault(game.arm, []).append(game)
    summaries: dict[str, ArmPlacementSummary] = {}
    for arm, arm_games in by_arm.items():
        scored = [game for game in arm_games if game.placement_score is not None]
        credits = [game.win_credit for game in scored if game.win_credit is not None]
        summaries[arm] = ArmPlacementSummary(
            arm=arm,
            games=len(arm_games),
            scored=len(scored),
            unknown=len(arm_games) - len(scored),
            mean_placement_score=(
                sum(game.placement_score for game in scored if game.placement_score is not None)
                / len(scored)
                if scored
                else None
            ),
            mean_win_credit=(sum(credits) / len(credits) if credits else None),
        )
    return summaries


@dataclass(frozen=True)
class ConcordanceReport:
    """How often the placement difference and the win difference of a pair agree.

    Pairs are formed like the paired comparison forms them (same seed, same
    tested seat, same opposing decks; duplicates pair off in game-id order).
    A pair is concordant when both differences are non-zero with the same
    sign, discordant when they are non-zero with opposite signs, tied when
    either difference is zero, and unknown when a placement score or a win
    credit is missing. ``rate`` is the concordant share of the concordant plus
    discordant pairs, or ``None`` when no pair decided either way. This is a
    descriptive count for the Stage-1 screening question, not a test and not
    a verdict: no threshold is applied anywhere in this module.
    """

    pairs: int
    concordant: int
    discordant: int
    tied: int
    unknown_pairs: int
    unpaired_base: int
    unpaired_variant: int
    seedless: int
    rate: float | None
    arms: dict[str, ArmPlacementSummary]


def placement_concordance(
    games: Sequence[ArmPlacementGame], *, base_arm: str, variant_arm: str
) -> ConcordanceReport:
    """Pair the two arms' games and count placement/win agreement per pair."""

    def index(
        arm: str,
    ) -> tuple[dict[tuple[int, int, tuple[str, ...]], list[ArmPlacementGame]], int]:
        found: dict[tuple[int, int, tuple[str, ...]], list[ArmPlacementGame]] = {}
        seedless = 0
        for game in games:
            if game.arm != arm:
                continue
            if game.seed is None:
                seedless += 1
                continue
            found.setdefault((game.seed, game.seat, game.opponents), []).append(game)
        for grouped in found.values():
            grouped.sort(key=lambda game: game.game_id)
        return found, seedless

    base_index, base_seedless = index(base_arm)
    variant_index, variant_seedless = index(variant_arm)
    seedless = base_seedless + variant_seedless

    pairs = concordant = discordant = tied = unknown_pairs = 0
    unpaired_base = unpaired_variant = 0
    keys = sorted(set(base_index) | set(variant_index))
    for key in keys:
        base_games = base_index.get(key, [])
        variant_games = variant_index.get(key, [])
        matched = min(len(base_games), len(variant_games))
        unpaired_base += len(base_games) - matched
        unpaired_variant += len(variant_games) - matched
        for base_game, variant_game in zip(
            base_games[:matched], variant_games[:matched], strict=True
        ):
            pairs += 1
            if (
                base_game.placement_score is None
                or variant_game.placement_score is None
                or base_game.win_credit is None
                or variant_game.win_credit is None
            ):
                unknown_pairs += 1
                continue
            placement_diff = variant_game.placement_score - base_game.placement_score
            win_diff = variant_game.win_credit - base_game.win_credit
            if placement_diff == 0.0 or win_diff == 0.0:
                tied += 1
            elif (placement_diff > 0.0) == (win_diff > 0.0):
                concordant += 1
            else:
                discordant += 1
    decided = concordant + discordant
    return ConcordanceReport(
        pairs=pairs,
        concordant=concordant,
        discordant=discordant,
        tied=tied,
        unknown_pairs=unknown_pairs,
        unpaired_base=unpaired_base,
        unpaired_variant=unpaired_variant,
        seedless=seedless,
        rate=(concordant / decided if decided else None),
        arms=summarize_arm_games(games),
    )
