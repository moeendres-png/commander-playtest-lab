"""Per-card outcomes from simulated games: first dealt hand versus not.

The shuffle decides which seven cards a seat is dealt, so "the card is in the first dealt
hand" is a randomised exposure inside every game. The win rate of that seat with the card in
its first hand minus the win rate without it is therefore a fair comparison, unlike "the card
was cast", which depends on how the pilot played. Everything here reads the recorded game
logs (``games.py``) and decides no rule. The result is a ``SIMULATED_RESULT``: these pilots,
this pod set, this engine commit. It says nothing about pilot quality or about cards whose
value arrives late.

Cards seen by the end of the seat's third own turn are reported as a secondary count only:
effect draws and mulligan bottoms depend on play, so that set is NOT randomised.

The splits "drawn" and "played" (#2567) cover the whole game. Drawn: the card was in the own
hand at any decision after the mulligans (opening cards, draws, tutors and cards returned to the
hand alike), or a public event shows it leaving the own hand. Played: the seat's own priority
answer casts it or plays it as a land, or a public event shows the seat casting it or putting it
onto the battlefield from anywhere but outside the game (so no token); a card is never played
because it is in a graveyard or in exile. Both filter by card names observed in the stand's own
hand or graveyard, because game logs carry no card owner IDs. A log records the hand only at
decisions and names no drawn card, so "drawn" is a lower bound. A log without an event list counts
as played only the own answers and cards moved from hand to the own battlefield.

A replayed game counts once (#2567): games with the same transcript hash (or, in a log without
one, the same seed and complete setup) at the same decks, engine, bridge jar and pilot are one
game; ``games_repeated`` of ``games_recorded`` names the rest. A log with too little data to
tell is counted as a game of its own and named in ``games_repeat_unchecked``.

Games are counted per deck state (#1657): a seat is grouped by (``deck_id``, ``deck_hash``) of
the log header. Logs written before the header carried a hash form the visible stand "Stand
unbekannt" with its own n/N and are never added to a known stand. Several known stands of one
deck are combined only stratified (one difference per stand, Mantel-Haenszel weights), with the
number of strata in the answer, and never across a change of engine, bridge jar, pilot, decision
policy or pod set.

Since #1683 a stratum is (deck state, table size): the table size is the number of seats in the
log header (``seats``), read as written and never invented. A log whose header names no complete
seat list forms the stratum "Tischgröße unbekannt" with its own n/N; it is never added to a known
table size, and unknown is never equal to unknown. Strata of different table sizes are never
combined. Both axes come from one axis list (``STRATUM_AXES``), so a further axis (the pilot
fingerprint of #1687) joins the same grouping and the same mixing check.

Since #1694 the answer carries one table per value of the axes that must be equal (``cohorts``,
one per cell of table size and pilot fingerprint): the deck states of one cell are combined
stratified inside their own table by the same rules, while the top level never combines two
cells. A single stratum of another cell no longer takes the stratified view from all others.

Since #1687 a stratum is (deck state, table size, pilot fingerprint): a change of the pilot at
one deck state gives separate strata instead of refusing the whole answer. A log whose header
names no fingerprint (written before #1658) forms the stratum "Pilot unbekannt" with its own
n/N; it is never added to a known fingerprint, and unknown is never equal to unknown. Strata of
different fingerprints are never combined. ``MixedPilotError`` remains only where games would
really be counted together: inside "Pilot unbekannt", when its logs name different pilot
versions.

Since #1662 only logs of the cohort ``SIMULATED_RESULT`` are counted (``games.game_cohort``). A
game with a human seat (``PLAYED_GAME``, also a log written before #1662 whose header names
``human_seats``) is never an exposure, never a skipped game and never part of any n here; the
answer names the number of such logs per deck apart (``played_cohort``). A log whose cohort
cannot be read is counted in neither cohort (fail-closed) and named apart as well.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import zlib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Literal, NamedTuple, NotRequired, TypedDict, cast

from commander_lab.bridge_qualification import BRIDGE_AHEAD, BRIDGE_ALIGNED

from . import series_record
from .games import COHORT_PLAYED, COHORT_SIMULATED, COHORT_UNKNOWN, LOG_SCHEMA, game_cohort
from .simulations import wilson_score_interval

# 3 since #1683: strata of deck state and table size; ``unknown_strata`` replaces ``unknown_stand``.
# 4 since #1694: ``cohorts`` holds one combined table per table size.
# 5 since #1687: the pilot fingerprint is an axis (``pilot_fingerprint`` per stratum, cohorts per
# table size and fingerprint, ``pooling.differing_axes``); a pilot change no longer refuses.
# 6 since #1662: ``played_cohort`` names the logs with a human seat (and those of unreadable
# cohort) per deck apart; they are counted nowhere else.
SCHEMA = "studio-card-outcomes-6"
DATA_CLASS = "SIMULATED_RESULT"
ESTIMAND = (
    "win rate with the card in the first dealt hand minus without; "
    "simulated games, these pilots, this pod set"
)
DEFAULT_MIN_EXPOSED = 100
DEFAULT_DIM_THRESHOLD = 30
EXPOSURE_BIAS_WARNING = (
    "Gezogen-Raten sind expositionsverzerrt (gewonnene Partien sind länger); "
    "Gespielt-Raten überzeichnen Finisher. Entscheidend ist die Differenz mit CI, nicht die Roh-Rate."
)
MULLIGAN_CLASS = "mulligan"
TAKE_MULLIGAN_LABEL = "Take mulligan"
PRIORITY_CLASS = "priority"
OWN_TURNS_SECONDARY = 3
# A typical card is in the first seven of a 99-card library about 7 % of the time.
EXPECTED_EXPOSURE = 7 / 99
CACHE_DIR = ".outcomes-cache"
# 3 since #1657: a seat carries the deck state (``deck_hash``, ``revision_id``) of the header;
# a version-2 entry knows no hash and is read again from its log. 4 since #1658: a game
# carries the pilot fingerprint of the header. 5 since #1683: a game carries the table size of
# the header; a version-4 entry knows none and is read again from its log. #1687 groups by the
# pilot fingerprint the entry has carried since version 4, so the cached structure is unchanged.
# 6 since #1662: an entry names its cohort (``data_class``) and only simulated games are cached;
# a version-5 entry may hold the exposure of a game with a human seat and is read again.
# 7 since #2567: drawn and played cover the whole game, a game carries its replay key; older
# entries know neither. An entry lacking any field of the exposure is a miss as well.
CACHE_VERSION = 7
PARALLEL_MIN_LOGS = 8  # cold logs before a process pool pays for itself
MAX_WORKERS = 4
CHANCE_RATE = 0.05
_DECK_HASH = re.compile(r"[0-9a-f]{64}")
# The scalar keys that open every frame line; None groups mean JSON ``null``.
_FRAME_HEAD = re.compile(
    rb'\{\s*"kind"\s*:\s*"frame"\s*,[^{}\[\]]{0,300}?"turn"\s*:\s*(-?\d+|null)\s*,'
    rb'[^{}\[\]]{0,300}?"active_seat"\s*:\s*(-?\d+|null)\s*,\s*"seat"\s*:\s*(-?\d+|null)\s*,'
    rb'\s*"decision_class"\s*:\s*"([^"\\]*)"'
)
# A list of JSON strings as the value of a key; quotes inside a text are escaped, so a key
# pattern never matches inside one.
_STRINGS = rb'\s*:\s*\[(?:\s*"[^"\\]*(?:\\.[^"\\]*)*"\s*,?)*\s*\]'
_OWN_CARD_LISTS = re.compile(rb'"(?:hand|graveyard)"' + _STRINGS)
_CHOSEN = re.compile(rb'"chosen"' + _STRINGS)
# Only permanents carry a "name" key in a frame line.
_PERMANENT_NAMES = re.compile(rb'"name"\s*:\s*"[^"\\]*(?:\\.[^"\\]*)*"')
_PLAYER_ROW = re.compile(rb'\{\s*"seat"\s*:\s*(\d+)\s*,')

Result = Literal["win", "loss", "draw"]
CardStatus = Literal["MEASURED", "INSUFFICIENT_SAMPLE"]


class SeatExposure(TypedDict):
    seat: int
    deck_id: str
    commanders: list[str]
    first_dealt_hand: list[str] | None
    mulligans_taken: int
    seen_by_own_turn_3: list[str]
    result: Result
    win_credit: float
    # The deck state of the seat (#1657); missing or None in a log without one.
    deck_hash: NotRequired[str | None]
    revision_id: NotRequired[str | None]
    # Exposure splits (#1923, whole game since #2567): cards seen in the own hand, cards cast or
    # played, and the evidence :func:`aggregate` needs to keep only the deck's own cards: names
    # proven own (hand, mulligans included, and graveyard) and names events show leaving the hand.
    drawn_cards: NotRequired[list[str]]
    played_cards: NotRequired[list[str]]
    owned_cards: NotRequired[list[str]]
    from_hand_cards: NotRequired[list[str]]


class GameExposure(TypedDict):
    game_id: str
    seed: int | None
    engine_commit: str | None
    bridge_jar_sha256: NotRequired[str | None]
    bridge_qualification_state: NotRequired[str | None]
    covered_by_sealed_epoch: NotRequired[bool]
    pilot: str | None
    # The pilot fingerprint of the header (#1658); missing or None in a log without one.
    pilot_fingerprint: NotRequired[str | None]
    # The number of seats of the header (#1683); missing or None when the header names no
    # complete seat list ("Tischgröße unbekannt").
    table_size: NotRequired[int | None]
    decision_policy: str | None
    # Equal for two logs of one identical game (#2567); None when the log cannot tell.
    replay_key: NotRequired[str | None]
    winner_seats: list[int]
    seats: list[SeatExposure]


class SecondaryCount(TypedDict):
    games_seen_by_own_turn_3: int
    wins_seen_by_own_turn_3: float
    note: str


class SplitMetrics(TypedDict):
    exposed: int
    wins: float
    win_rate: float | None
    ci_low: float | None
    ci_high: float | None
    diff_vs_deck: float | None
    diff_ci_low: float | None
    diff_ci_high: float | None
    rate_per_100_exposures: float | None
    dimmed: bool


class CardSplits(TypedDict):
    opening_hand: SplitMetrics
    drawn: SplitMetrics
    played: SplitMetrics


class CardOutcome(TypedDict):
    card: str
    status: CardStatus
    reason: str | None
    games_total: int
    games_in_first_hand: int
    wins_in_first_hand: float
    games_not_in_first_hand: int
    wins_not_in_first_hand: float
    rate_in: float | None
    rate_in_ci95: list[float] | None
    rate_not: float | None
    rate_not_ci95: list[float] | None
    difference_pp: float | None
    difference_ci95_pp: list[float] | None
    secondary: SecondaryCount
    splits: NotRequired[CardSplits]
    # Pooled row only: the number of strata (deck states of one table size) whose own
    # difference enters this row.
    strata: NotRequired[int]


class PodCount(TypedDict):
    opponents: list[str]
    games: int


class DifferingAxis(TypedDict):
    field: str
    values: list[str | int | None]


class Pooling(TypedDict):
    status: Literal["NO_KNOWN_STAND", "SINGLE_STAND", "POOLED", "NOT_POOLED"]
    reason: str | None
    method: str | None
    # NOT_POOLED because an axis that must be equal differs (#1683): the first such axis by its
    # field ("table_size", "pilot_fingerprint") and its values, so the page can explain it in
    # German; ``differing_axes`` (#1687) lists every such axis in ``STRATUM_AXES`` order.
    differing_axis: NotRequired[str | None]
    differing_values: NotRequired[list[str | int | None]]
    differing_axes: NotRequired[list[DifferingAxis]]


class CardOutcomeTable(TypedDict):
    schema: str
    status: Literal["OK", "NO_GAMES", "NOT_POOLED"]
    deck_id: str
    data_class: str
    estimand: str
    min_exposed: int
    games_total: int
    # #2567: finished games of this table before repeats were taken out (the denominator), the
    # repeats taken out, and the games that could not be checked (counted as games of their own).
    games_recorded: int
    games_repeated: int
    games_repeat_unchecked: int
    games_skipped: int
    games_skipped_unreadable: int
    seats_without_opening_hand: int
    duplicate_logs_ignored: int
    multi_seat_games: int
    comparisons: int
    expected_chance_findings: float
    draw_games: int
    mulligans_taken: int
    engine_commits: list[str]
    bridge_jar_sha256s: list[str]
    bridge_qualification_states: list[str]
    covered_by_sealed_epoch: bool
    pilots: list[str]
    decision_policies: list[str]
    seeds: int
    pods: list[PodCount]
    commanders_excluded: list[str]
    warnings: list[str]
    cards: list[CardOutcome]
    exposure_bias_warning: NotRequired[str]
    dim_threshold: NotRequired[int]
    # One stratum (#1657, #1683, #1687): its deck state (None = "Stand unbekannt"), its table
    # size (None = "Tischgröße unbekannt"), its pilot fingerprint (None = "Pilot unbekannt")
    # and the Studio revisions the logs name for it.
    deck_hash: NotRequired[str | None]
    table_size: NotRequired[int | None]
    pilot_fingerprint: NotRequired[str | None]
    revision_ids: NotRequired[list[str]]
    # The answer for a deck (``stand_tables``): the strata whose every axis is known, the
    # strata with an unknown axis apart, each with its own n/N.
    strata: NotRequired[int]
    pooling: NotRequired[Pooling]
    stands: NotRequired[list[CardOutcomeTable]]
    unknown_strata: NotRequired[list[CardOutcomeTable]]
    # One table per value of the axes that must be equal (#1694, #1687: table size and pilot
    # fingerprint), each combining only its own strata; empty when the known strata share them.
    cohorts: NotRequired[list[CardOutcomeTable]]
    # The games with a human seat and those of unreadable cohort, apart (#1662, top level only).
    played_cohort: NotRequired[PlayedCohort]


class UnrankedCard(TypedDict):
    card: str
    status: CardStatus
    reason: str | None


class Ranking(TypedDict):
    ranked: list[CardOutcome]
    unranked: list[UnrankedCard]


class LoadReport(TypedDict):
    exposures: list[GameExposure]
    skipped_with_deck: dict[str, int]
    skipped_unreadable: int
    skipped_ids: list[str]
    duplicate_logs: int
    pool_fallback: bool
    # #1662: games of the cohort PLAYED_GAME (any status; ``played_finished_with_deck`` the
    # ended ones) and games of unreadable cohort, per deck id their header names and in all,
    # each game once by its game id; never in ``exposures``, ``skipped_with_deck`` or
    # ``skipped_unreadable``.
    played_with_deck: dict[str, int]
    played_finished_with_deck: dict[str, int]
    played_games: int
    cohort_unknown_with_deck: dict[str, int]
    cohort_unknown_games: int
    # #1660 (S1): logs excluded fail-closed because a series manifest does not name them
    # (foreign logs) or because their series has a DETERMINISM_VIOLATION or unreadable/corrupt
    # manifest/journal.
    skipped_foreign: int
    skipped_determinism_violation: int


class PlayedCohort(TypedDict):
    """The games of a deck that no figure of the answer counts (#1662), each with its own n.

    ``games`` counts the games with a human seat (``PLAYED_GAME``, any status, each game once by
    its game id) naming the deck, ``games_finished`` the ended ones among them;
    ``games_cohort_unknown`` the games naming the deck whose cohort cannot be read. ``None`` is
    "unbekannt" (the answer was built without reading the folder), never 0.
    """

    data_class: str
    games: int | None
    games_finished: int | None
    games_cohort_unknown: int | None
    source: str
    counted_in_simulation: bool


# --- reading one log -------------------------------------------------------------------


def _int(value: object) -> int | None:
    return value if type(value) is int else None


def _str(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _names(value: object) -> list[str] | None:
    if not isinstance(value, list):
        return None
    return [item for item in value if isinstance(item, str)]


def _credit(seat: int, winners: Sequence[int]) -> tuple[Result, float]:
    if seat in winners:
        return ("win", 1.0) if len(winners) == 1 else ("draw", 1.0 / len(winners))
    return ("draw", 0.0) if not winners else ("loss", 0.0)


def _deck_hash(value: object) -> str | None:
    """A header hash names a deck state only as 64 lowercase hex digits; else unknown."""
    return value if isinstance(value, str) and _DECK_HASH.fullmatch(value) else None


def _table_size(seat_rows: object) -> int | None:
    """The table size a header names: the number of its seat rows, or None (#1683).

    Only a complete seat list counts: a non-empty list of rows that each carry an integer seat,
    numbered 0 .. n-1 without gaps or repeats. Anything else is "Tischgröße unbekannt": the
    size is never guessed from the seats that happen to be readable.
    """
    if not isinstance(seat_rows, list) or not seat_rows:
        return None
    seats: list[int] = []
    for row in seat_rows:
        seat = _int(row.get("seat")) if isinstance(row, dict) else None
        if seat is None:
            return None
        seats.append(seat)
    return len(seats) if sorted(seats) == list(range(len(seats))) else None


def _own_play(label: str) -> str | None:
    """The card a priority answer casts or plays as a land ("<card> — Cast <card>"), else None."""
    name, found, rule = label.partition(" \u2014 ")
    return name if found and rule.startswith(("Cast ", "Play ")) else None


def _event_cards(events: Sequence[object], seat: int) -> tuple[set[str], set[str]]:
    """What the public events show of ``seat``: cards cast or put onto the battlefield, and cards
    moved out of its hand. A token enters from outside the game and is neither."""
    player = f"P{seat + 1}"
    played: set[str] = set()
    from_hand: set[str] = set()
    for event in events:
        if (
            not isinstance(event, dict)
            or event.get("player_player") != player
            or event.get("public_identity") is False
        ):
            continue
        if event.get("type") == "SPELL_CAST" and event.get("source_hidden") is not True:
            if name := _str(event.get("source_name")):
                played.add(name)
        elif event.get("type") == "ZONE_CHANGE" and event.get("target_hidden") is not True:
            origin, name = _str(event.get("from")), _str(event.get("target_name"))
            if origin is None or name is None:
                continue  # an unknown origin is never guessed
            if origin == "HAND":
                from_hand.add(name)
            if event.get("to") == "BATTLEFIELD" and origin != "OUTSIDE":
                played.add(name)
    return played, from_hand


def _zone_names(row: dict[str, object], zone: str) -> list[str]:
    items = row.get(zone)
    if not isinstance(items, list):
        return []
    names = (item.get("name") if isinstance(item, dict) else item for item in items)
    return [name for name in names if isinstance(name, str) and name]


def _seat_exposure(
    seat: int,
    deck_id: str,
    commanders: list[str],
    frames: Sequence[dict[str, object]],
    winners: Sequence[int],
    *,
    events: Sequence[object],
    deck_hash: str | None = None,
    revision_id: str | None = None,
) -> SeatExposure:
    """One seat's exposure. ``events`` is the public event list of the result, empty if none."""
    first: list[str] | None = None
    taken = 0
    seen: set[str] = set()
    drawn: set[str] = set()
    owned: set[str] = set()
    played, from_hand = _event_cards(events, seat)
    own_turns: set[int] = set()
    for frame in frames:
        turn = _int(frame.get("turn"))
        if _int(frame.get("active_seat")) == seat and turn is not None:
            own_turns.add(turn)
        if _int(frame.get("seat")) != seat:
            continue  # only the deciding seat's own hand is visible
        hand = _hand_of(frame, seat)
        owned.update(hand or ())
        if frame.get("decision_class") == MULLIGAN_CLASS:
            chosen = _names(frame.get("chosen")) or []
            if TAKE_MULLIGAN_LABEL in chosen:
                taken += 1
            if first is None and hand:
                first = list(hand)
        else:
            drawn.update(hand or ())
            if frame.get("decision_class") == PRIORITY_CLASS:
                for label in _names(frame.get("chosen")) or []:
                    if name := _own_play(label):
                        played.add(name)
            for p in _player_rows(frame):
                if _int(p.get("seat")) != seat:
                    continue
                owned.update(_zone_names(p, "graveyard"))
                if not events:
                    # Without events a token cannot be told apart: only a card that was in the
                    # own hand and no longer is counts as put onto the battlefield.
                    moved = set(_zone_names(p, "battlefield")) & drawn
                    played.update(moved.difference(hand or ()))
        if hand and len(own_turns) <= OWN_TURNS_SECONDARY:
            seen.update(hand)
    result, credit = _credit(seat, winners)
    return {
        "seat": seat,
        "deck_id": deck_id,
        "commanders": commanders,
        "first_dealt_hand": first,
        "mulligans_taken": taken,
        "seen_by_own_turn_3": sorted(seen),
        "drawn_cards": sorted(drawn),
        "played_cards": sorted(played),
        "owned_cards": sorted(owned),
        "from_hand_cards": sorted(from_hand),
        "result": result,
        "win_credit": credit,
        "deck_hash": deck_hash,
        "revision_id": revision_id,
    }


def _player_rows(frame: dict[str, object]) -> list[dict[str, object]]:
    players = frame.get("players")
    if not isinstance(players, list):
        return []
    return [row for row in players if isinstance(row, dict)]


def _hand_of(frame: dict[str, object], seat: int) -> list[str] | None:
    """The hand of ``seat`` only when ``seat`` is the deciding seat (others are hidden)."""
    if _int(frame.get("seat")) != seat:
        return None
    for row in _player_rows(frame):
        if _int(row.get("seat")) == seat:
            return _names(row.get("hand")) or None
    return None


def _opt_int(raw: bytes) -> int | None:
    return None if raw == b"null" else int(raw)


def _unpacked(path: Path) -> bytes:
    """The whole log as bytes; a packed log is inflated straight from its bytes."""
    data = path.read_bytes()
    if path.suffix != ".gz":
        return data
    parts: list[bytes] = []
    while data:
        inflater = zlib.decompressobj(wbits=31)
        parts.append(inflater.decompress(data))
        if not inflater.eof:
            raise EOFError("truncated gzip member")
        data = inflater.unused_data
    return b"".join(parts)


def _result_line(raw: bytes) -> tuple[dict[str, object] | None, int]:
    """The result record when it is the last complete line, and where that line starts."""
    end = raw.rfind(b"\n")
    start = raw.rfind(b"\n", 0, max(end, 0)) + 1
    if end < 0 or b'"result"' not in raw[start : start + 200]:
        return None, len(raw)
    entry = json.loads(raw[start:end])
    if not isinstance(entry, dict) or entry.get("kind") != "result":
        return None, len(raw)
    return entry, start


def _own_cards(
    raw: bytes, start: int, end: int, seat: int, *, permanents: bool
) -> list[bytes] | None:
    """The hand and graveyard (and permanent names) of ``seat``'s row in a frame line, unparsed;
    None when the line has no such row."""
    for row in _PLAYER_ROW.finditer(raw, start, end):
        if int(row.group(1)) == seat:
            following = _PLAYER_ROW.search(raw, row.end(), end)
            stop = end if following is None else following.start()
            found = _OWN_CARD_LISTS.findall(raw, row.end(), stop)
            if permanents:
                found += _PERMANENT_NAMES.findall(raw, row.end(), stop)
            return found
    return None


def _scan(
    path: Path, *, fast: bool
) -> tuple[dict[str, object] | None, dict[str, object] | None, list[dict[str, object]]]:
    """Header, last result record and the frames that can matter, from one line stream.

    ``fast`` skips ``json.loads`` for a frame line whose head (turn, active seat, deciding
    seat, decision class) is read by pattern when the frame is not a mulligan decision, the
    deciding seat is already past its ``OWN_TURNS_SECONDARY``-th own turn and the line shows
    nothing new: no answer that casts or plays a card, and the same own hand and graveyard (in
    a log without events also the same own permanents) as the last such line of this seat. Such
    a frame can only add an own turn, which is kept as a stub. A line whose head does not match
    is always parsed.
    """
    header: dict[str, object] | None = None
    frames: list[dict[str, object]] = []
    own_turns: dict[int, set[int]] = {}
    shown: dict[int, list[bytes]] = {}
    raw = _unpacked(path)
    result, stop = _result_line(raw)
    with_events = (
        result is not None
        and isinstance(result.get("event_log"), list)
        and bool(result.get("event_log"))
    )
    pos = 0
    while pos < stop:
        end = raw.find(b"\n", pos)
        if end < 0:
            break  # after the last newline: nothing, or an entry still being written
        start, pos = pos, end + 1
        match = _FRAME_HEAD.match(raw, start, end) if fast and own_turns else None
        if match is not None and match.group(4) != MULLIGAN_CLASS.encode():
            turn, active, deciding = (_opt_int(g) for g in match.groups()[:3])
            new_turn = False
            if active in own_turns and turn is not None and turn not in own_turns[active]:
                own_turns[active].add(turn)
                new_turn = True
            needed = deciding is not None and deciding in own_turns
            if needed and deciding is not None and len(own_turns[deciding]) > OWN_TURNS_SECONDARY:
                cards = _own_cards(raw, start, end, deciding, permanents=not with_events)
                needed = cards is None or shown.get(deciding) != cards
                if cards is not None:
                    shown[deciding] = cards
                if not needed and match.group(4) == PRIORITY_CLASS.encode():
                    answer = _CHOSEN.search(raw, start, end)
                    needed = answer is None or any(
                        word in answer.group() for word in (b"Cast ", b"Play ")
                    )
            if not needed:
                if new_turn:
                    frames.append({"kind": "frame", "turn": turn, "active_seat": active})
                continue
        entry = json.loads(raw[start:end])
        if not isinstance(entry, dict):
            continue
        kind = entry.get("kind")
        if kind == "header":
            if header is None:
                header = entry
                rows = entry.get("seats")
                for row in rows if isinstance(rows, list) else []:
                    seat = _int(row.get("seat")) if isinstance(row, dict) else None
                    if seat is not None:
                        own_turns[seat] = set()
        elif kind == "result":
            result = entry
        elif kind == "frame":
            frames.append(entry)
            turn, active = _int(entry.get("turn")), _int(entry.get("active_seat"))
            if active in own_turns and turn is not None:
                own_turns[active].add(turn)
    return header, result, frames


def _replay_key(
    header: dict[str, object],
    result: dict[str, object],
    seat_rows: Sequence[dict[str, object]],
    bridge_sha: str | None,
) -> str | None:
    """What two logs of one identical game share (#2567), or None when the log cannot tell.

    Decks, engine, bridge jar and pilot are always part of it. With a transcript hash that hash
    names the game; without one, seed and the whole table setup must be recorded, and a log
    that lacks a part of it is never merged with another.
    """
    rows = sorted(seat_rows, key=lambda row: _int(row.get("seat")) or 0)
    setup = [
        _str(header.get("engine_commit")),
        bridge_sha,
        _str(header.get("pilot_fingerprint")),
        _str(header.get("decision_policy")),
        [_deck_hash(row.get("deck_hash")) for row in rows],
    ]
    transcript = _str(result.get("semantic_transcript_sha256"))
    if transcript is not None:
        identity: list[object] = ["transcript", transcript, *setup]
    else:
        seed = _int(header.get("seed"))
        strategy = _str(header.get("strategy"))
        complete = (
            seed is not None
            and strategy is not None
            and _table_size(header.get("seats")) is not None
            and all(value is not None for value in setup)
            and all(
                _deck_hash(row.get("deck_hash")) and row.get("style") is not None for row in rows
            )
        )
        if not complete:
            return None
        identity = [
            "setup",
            seed,
            [[row.get(k) for k in ("seat", "deck_id", "pilot", "style")] for row in rows],
            strategy,
            header.get("free_mulligans"),
            header.get("range_of_influence"),
            *setup,
        ]
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()


# One read log: its exposure (or None), the deck ids its header names, its cohort (#1662) and,
# for a log with a readable header outside the simulated cohort, its game id and whether it ended
# ("finished"); None otherwise.
type Read = tuple[GameExposure | None, list[str], str, tuple[str, bool] | None]


def _read_log(path: Path, *, fast: bool = True) -> Read:
    """The exposure of one log (or None), the deck ids named in its header and its cohort.

    Only a log of the cohort ``SIMULATED_RESULT`` has an exposure (#1662); a log with a human
    seat (``PLAYED_GAME``) or of unreadable cohort (``UNKNOWN``) gives None with its deck ids,
    and so does a log without a readable header (cohort ``UNKNOWN``, no deck ids).
    """
    try:
        header, result, frames = _scan(path, fast=fast)
    except (OSError, EOFError, ValueError, zlib.error):
        return None, [], COHORT_UNKNOWN, None
    if header is None or header.get("schema") != LOG_SCHEMA:
        return None, [], COHORT_UNKNOWN, None
    seats_raw = header.get("seats")
    seat_rows = [s for s in seats_raw if isinstance(s, dict)] if isinstance(seats_raw, list) else []
    deck_ids = [d for d in (_str(s.get("deck_id")) for s in seat_rows) if d]
    cohort = game_cohort(header)
    game_id = _str(header.get("game_id")) or path.name.split(".jsonl", 1)[0]
    if cohort != COHORT_SIMULATED:
        ended = result is not None and result.get("status") == "finished"
        return None, deck_ids, cohort, (game_id, ended)
    if result is None or result.get("status") != "finished":
        return None, deck_ids, cohort, None
    winners_raw = result.get("winner_seats")
    winners = (
        sorted({w for w in (_int(x) for x in winners_raw) if w is not None})
        if isinstance(winners_raw, list)
        else []
    )
    raw_events = result.get("event_log")
    events = raw_events if isinstance(raw_events, list) else []
    seats: list[SeatExposure] = []
    for row in seat_rows:
        seat, deck_id = _int(row.get("seat")), _str(row.get("deck_id"))
        if seat is None or deck_id is None:
            continue
        seats.append(
            _seat_exposure(
                seat,
                deck_id,
                _names(row.get("commanders")) or [],
                frames,
                winners,
                events=events,
                deck_hash=_deck_hash(row.get("deck_hash")),
                revision_id=_str(row.get("studio_revision_id")),
            )
        )
    bridge_sha = _str(header.get("bridge_jar_sha256")) or _str(result.get("bridge_jar_sha256"))
    qual_state = _str(header.get("bridge_qualification_state")) or _str(
        result.get("bridge_qualification_state")
    )
    covered = (
        header.get("covered_by_sealed_epoch") is True
        and qual_state == BRIDGE_ALIGNED
        and bridge_sha is not None
    )
    return (
        {
            "game_id": game_id,
            "seed": _int(header.get("seed")),
            "engine_commit": _str(header.get("engine_commit")),
            "bridge_jar_sha256": bridge_sha,
            "bridge_qualification_state": qual_state,
            "covered_by_sealed_epoch": covered,
            "pilot": _str(header.get("pilot")),
            "pilot_fingerprint": _deck_hash(header.get("pilot_fingerprint")),
            "table_size": _table_size(seats_raw),
            "decision_policy": _str(header.get("decision_policy")),
            "replay_key": _replay_key(header, result, seat_rows, bridge_sha),
            "winner_seats": winners,
            "seats": seats,
        },
        deck_ids,
        cohort,
        None,
    )


def _cache_file(path: Path) -> Path:
    return path.parent / CACHE_DIR / f"{path.name}.json"


def _valid_seat(row: object) -> bool:
    """One cached seat entry, field by field: ``aggregate`` reads every one of these."""
    # Every field _read_log writes must be there: a missing one would read as "nothing".
    if not isinstance(row, dict) or not row.keys() >= SeatExposure.__annotations__.keys():
        return False
    hand = row.get("first_dealt_hand")
    credit = row.get("win_credit")
    deck_hash = row.get("deck_hash")
    revision_id = row.get("revision_id")
    return (
        type(row.get("seat")) is int
        and isinstance(row.get("deck_id"), str)
        and isinstance(row.get("commanders"), list)
        and all(isinstance(name, str) for name in row["commanders"])
        and (hand is None or (isinstance(hand, list) and all(isinstance(c, str) for c in hand)))
        and type(row.get("mulligans_taken")) is int
        and all(
            isinstance(row[key], list) and all(isinstance(c, str) for c in row[key])
            for key in (
                "seen_by_own_turn_3",
                "drawn_cards",
                "played_cards",
                "owned_cards",
                "from_hand_cards",
            )
        )
        and row.get("result") in ("win", "loss", "draw")
        and isinstance(credit, (int, float))
        and not isinstance(credit, bool)
        # A NaN or infinite credit parses as a float and would sail through the
        # type check, then poison every rate of the table; it is a miss instead.
        and math.isfinite(credit)
        and (deck_hash is None or _deck_hash(deck_hash) is not None)
        and (revision_id is None or isinstance(revision_id, str))
    )


def _valid_exposure(exposure: object) -> bool:
    """The whole cached exposure, structurally: anything less is a miss, never a crash.

    A cache entry is only a shortcut for re-reading the log. An entry that parses as JSON
    and matches version, size and mtime but is damaged inside (a seat that is no dict, a
    credit that is a string) used to sail through the shallow check and then raise inside
    ``aggregate`` — a 500 on the outcomes route. Such an entry is now rejected here and
    rebuilt from the log instead (#1267, robustness from the #1245 review).
    """
    if not isinstance(exposure, dict):
        return False
    if not exposure.keys() >= GameExposure.__annotations__.keys():
        return False
    winners = exposure.get("winner_seats")
    seats = exposure.get("seats")
    covered = exposure.get("covered_by_sealed_epoch")
    size = exposure.get("table_size")
    return (
        isinstance(exposure.get("game_id"), str)
        and (exposure.get("seed") is None or type(exposure.get("seed")) is int)
        and all(
            exposure.get(key) is None or isinstance(exposure.get(key), str)
            for key in (
                "engine_commit",
                "bridge_jar_sha256",
                "bridge_qualification_state",
                "pilot",
                "pilot_fingerprint",
                "decision_policy",
                "replay_key",
            )
        )
        and (covered is None or isinstance(covered, bool))
        and (size is None or (type(size) is int and size >= 1))
        and isinstance(winners, list)
        and all(type(w) is int for w in winners)
        and isinstance(seats, list)
        and all(_valid_seat(row) for row in seats)
    )


def _cached(cache: Path, size: int, mtime_ns: int) -> tuple[GameExposure, list[str]] | None:
    """A cached exposure, which is always one of a simulated game (#1662: ``data_class``)."""
    try:
        data = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    exposure, deck_ids = data.get("exposure"), data.get("deck_ids")
    if (
        data.get("version") != CACHE_VERSION
        or data.get("data_class") != COHORT_SIMULATED
        or data.get("size") != size
        or data.get("mtime_ns") != mtime_ns
        or not _valid_exposure(exposure)
        or not isinstance(deck_ids, list)
        or not all(isinstance(d, str) for d in deck_ids)
    ):
        return None
    return cast(GameExposure, exposure), deck_ids


def _store(
    cache: Path, size: int, mtime_ns: int, exposure: GameExposure, deck_ids: list[str]
) -> None:
    payload = {
        "version": CACHE_VERSION,
        "data_class": COHORT_SIMULATED,
        "size": size,
        "mtime_ns": mtime_ns,
        "exposure": exposure,
        "deck_ids": deck_ids,
    }
    # The temp name carries the thread id as well as the process id: two threads of one
    # process storing the same entry must not write through one shared temp file and
    # replace each other's half-written payload (#1267, robustness from the #1245 review).
    temp = cache.with_name(f"{cache.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        temp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        os.replace(temp, cache)
    except OSError:
        temp.unlink(missing_ok=True)  # a cache that cannot be written is only slower


def _lookup(path: Path) -> Read | None:
    """The cached read of a packed log, or None when it has to be read again."""
    try:
        stat = path.stat()
    except OSError:
        return None
    hit = _cached(_cache_file(path), stat.st_size, stat.st_mtime_ns)
    return None if hit is None else (hit[0], hit[1], COHORT_SIMULATED, None)


def _read_and_cache(path: Path) -> Read:
    """Read a packed log and keep its exposure (finished simulated games only)."""
    try:
        stat = path.stat()
    except OSError:
        return None, [], COHORT_UNKNOWN, None
    read = _read_log(path, fast=True)
    exposure, deck_ids, cohort, _ident = read
    if exposure is not None and cohort == COHORT_SIMULATED:
        _store(_cache_file(path), stat.st_size, stat.st_mtime_ns, exposure, deck_ids)
    return read


def _read(path: Path, *, fast: bool = True) -> Read:
    """``_read_log`` through the per-log cache (finished packed simulated logs only)."""
    if not fast or path.suffix != ".gz":
        return _read_log(path, fast=fast)
    hit = _lookup(path)
    return _read_and_cache(path) if hit is None else hit


def game_exposures(log_path: str | Path) -> GameExposure | None:
    """Per-seat exposure of one finished game; None for an unfinished or failed game.

    A game without a ``result`` record, or whose status is not ``finished``, is skipped by
    the caller and never counted as a loss.
    """
    return _read(Path(log_path))[0]


def load_exposures(games_dir: str | Path) -> LoadReport:
    """Every usable game in a games folder, plus which logs were skipped and for which decks.

    Fail-closed series filtering (S1, #1660):
    - When ``games_dir`` itself contains a ``manifest.json`` (series directory), only logs whose
      ``game_id`` is listed in the manifest are admitted; any other log is ignored and counted in
      ``skipped_foreign``. If that manifest is corrupt/unreadable or its ``journal.jsonl`` shows a
      ``DETERMINISM_VIOLATION`` (or is corrupt/unreadable), all games of the series are excluded
      fail-closed and counted in ``skipped_determinism_violation``.
    - When ``games_dir / "series"`` exists, every series subdirectory containing ``manifest.json``
      or ``journal.jsonl`` is audited via :func:`series_record.audit_series_folder`. Member
      ``game_id``s of any series with a ``DETERMINISM_VIOLATION`` or corrupt/unreadable journal
      are excluded from ``exposures`` and counted in ``skipped_determinism_violation``. If any
      series manifest itself is corrupt/unreadable (so its member ``game_id``s are unknown), all
      logs in ``games_dir`` are excluded fail-closed in ``skipped_determinism_violation``.
    """
    folder = Path(games_dir)
    allowed_members: frozenset[str] | None = None
    excluded_game_ids: set[str] = set()
    exclude_all = False
    is_series_dir = False
    if folder.is_dir():
        manifest_entry = folder / "manifest.json"
        journal_entry = folder / "journal.jsonl"
        if (
            manifest_entry.exists()
            or manifest_entry.is_symlink()
            or journal_entry.exists()
            or journal_entry.is_symlink()
        ):
            is_series_dir = True
            audit = series_record.audit_series_folder(folder)
            if audit.violated:
                if audit.members is None:
                    exclude_all = True
                else:
                    allowed_members = audit.members
                    excluded_game_ids.update(audit.members)
            else:
                allowed_members = audit.members
        series_root = folder / "series"
        if series_root.is_dir():
            for child in sorted(series_root.iterdir()):
                if child.is_symlink() and not child.is_dir():
                    exclude_all = True
                    continue
                if not child.is_dir():
                    continue
                has_manifest = (child / "manifest.json").exists() or (
                    child / "manifest.json"
                ).is_symlink()
                has_journal = (child / "journal.jsonl").exists() or (
                    child / "journal.jsonl"
                ).is_symlink()
                if not has_manifest and not has_journal:
                    continue
                audit = series_record.audit_series_folder(child)
                if audit.violated:
                    if audit.members is None:
                        exclude_all = True
                    else:
                        excluded_game_ids.update(audit.members)
    paths: dict[str, Path] = {}
    if folder.is_dir():
        for path in sorted(folder.iterdir()):
            if is_series_dir and path.name == "journal.jsonl":
                continue
            if path.name.endswith((".jsonl.gz", ".jsonl")):
                key = path.name.split(".jsonl", 1)[0]
                if key not in paths or path.suffix == ".gz":
                    paths[key] = path
    exposures: list[GameExposure] = []
    skipped_with_deck: Counter[str] = Counter()
    unreadable = 0
    skipped_ids: list[str] = []
    seen_games: set[str] = set()
    duplicates = 0
    skipped_foreign = 0
    skipped_determinism_violation = 0
    ordered = sorted(paths.items())
    to_read: list[tuple[str, Path]] = []
    for key, path in ordered:
        if exclude_all:
            skipped_determinism_violation += 1
            continue
        if allowed_members is not None and key not in allowed_members:
            skipped_foreign += 1
            continue
        if key in excluded_game_ids:
            skipped_determinism_violation += 1
            continue
        to_read.append((key, path))
    # Every cache entry is read once: the hits are kept, the rest is read from its log.
    warmed: dict[Path, Read] = {}
    cold: list[Path] = []
    for _, path in to_read:
        if path.suffix == ".gz":
            hit = _lookup(path)
            if hit is None:
                cold.append(path)
            else:
                warmed[path] = hit
    pool_fallback = False
    if len(cold) >= PARALLEL_MIN_LOGS:
        try:
            with ProcessPoolExecutor(max_workers=min(MAX_WORKERS, os.cpu_count() or 1)) as pool:
                warmed.update(zip(cold, pool.map(_read_and_cache, cold, chunksize=4), strict=True))
        except Exception:
            # A pool that cannot start (restricted sandbox, no semaphore, interpreter
            # shutdown) must not lose the whole folder: the same reads run serially in
            # the loop below, only slower (#1267, robustness from the #1245 review).
            pool_fallback = True
    # game id -> (deck ids, ended) per cohort counted apart; one game under several file names
    # counts once, as an ended game when any of its logs ended (#1662).
    apart: dict[str, dict[str, tuple[set[str], bool]]] = {COHORT_PLAYED: {}, COHORT_UNKNOWN: {}}
    for key, path in to_read:
        if path in warmed:
            exposure, deck_ids, cohort, ident = warmed[path]
        elif path.suffix == ".gz":
            exposure, deck_ids, cohort, ident = _read_and_cache(path)
        else:
            exposure, deck_ids, cohort, ident = _read_log(path)
        header_gid = (
            exposure["game_id"]
            if exposure is not None
            else (ident[0] if ident is not None else None)
        )
        if header_gid is not None:
            if allowed_members is not None and header_gid not in allowed_members:
                skipped_foreign += 1
                continue
            if header_gid in excluded_game_ids:
                skipped_determinism_violation += 1
                continue
        # A game with a human seat, or of unreadable cohort, is counted apart and never as a
        # simulated game, a skipped game or an unreadable one (#1662). A log without a readable
        # header names no deck and stays an unreadable skipped log as before.
        if ident is not None and (cohort == COHORT_PLAYED or deck_ids):
            game_id, ended = ident
            known_decks, known_ended = apart[cohort].get(game_id, (set(), False))
            apart[cohort][game_id] = (known_decks | set(deck_ids), known_ended or ended)
            continue
        if exposure is not None:
            if exposure["game_id"] in seen_games:
                duplicates += 1  # the same game under another file name: first name wins
                continue
            seen_games.add(exposure["game_id"])
            exposures.append(exposure)
            continue
        skipped_ids.append(key)
        if not deck_ids:
            unreadable += 1
        for deck_id in set(deck_ids):
            skipped_with_deck[deck_id] += 1
    return {
        "exposures": exposures,
        "skipped_with_deck": dict(skipped_with_deck),
        "skipped_unreadable": unreadable,
        "skipped_ids": skipped_ids,
        "duplicate_logs": duplicates,
        "pool_fallback": pool_fallback,
        "played_with_deck": _per_deck(apart[COHORT_PLAYED].values()),
        "played_finished_with_deck": _per_deck(
            item for item in apart[COHORT_PLAYED].values() if item[1]
        ),
        "played_games": len(apart[COHORT_PLAYED]),
        "cohort_unknown_with_deck": _per_deck(apart[COHORT_UNKNOWN].values()),
        "cohort_unknown_games": len(apart[COHORT_UNKNOWN]),
        "skipped_foreign": skipped_foreign,
        "skipped_determinism_violation": skipped_determinism_violation,
    }


def _per_deck(games: Iterable[tuple[set[str], bool]]) -> dict[str, int]:
    """Games per deck id: a deck seated twice in one game counts once for that game."""
    counts: Counter[str] = Counter()
    for decks, _ended in games:
        counts.update(decks)
    return dict(counts)


# --- statistics ------------------------------------------------------------------------


def newcombe_difference(
    p1: float, ci1: tuple[float, float], p2: float, ci2: tuple[float, float]
) -> tuple[float, float, float]:
    """Newcombe hybrid score interval for ``p1 - p2`` built from two Wilson intervals.

    lower = d - sqrt((p1 - l1)^2 + (u2 - p2)^2), upper = d + sqrt((u1 - p1)^2 + (p2 - l2)^2).
    """
    d = p1 - p2
    lower = d - math.sqrt((p1 - ci1[0]) ** 2 + (ci2[1] - p2) ** 2)
    upper = d + math.sqrt((ci1[1] - p1) ** 2 + (p2 - ci2[0]) ** 2)
    return d, lower, upper


def wilson_unrounded(wins: float, total: int) -> tuple[float, float]:
    """The Wilson 95 % bounds of ``simulations.wilson_score_interval`` without rounding."""
    if total <= 0:
        return (0.0, 0.0)
    p = max(0.0, min(1.0, wins / total))
    z = 1.95996
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    spread = (
        z * math.sqrt(max(0.0, (p * (1.0 - p)) / total + (z * z) / (4.0 * total * total)))
    ) / denom
    return (max(0.0, center - spread), min(1.0, center + spread))


def _pp(value: float) -> float:
    return round(value * 100.0, 3)


def _split_metrics(
    wins_in: float,
    n_in: int,
    total_wins: float,
    total: int,
    *,
    dim_threshold: int = DEFAULT_DIM_THRESHOLD,
) -> SplitMetrics:
    n_not, wins_not = total - n_in, total_wins - wins_in
    rate_in = wins_in / n_in if n_in else None
    rate_not = wins_not / n_not if n_not else None
    ci_in = wilson_score_interval(wins_in, n_in) if n_in else None
    diff: float | None = None
    diff_lo: float | None = None
    diff_hi: float | None = None
    if rate_in is not None and rate_not is not None:
        d, lo, hi = newcombe_difference(
            rate_in, wilson_unrounded(wins_in, n_in), rate_not, wilson_unrounded(wins_not, n_not)
        )
        diff, diff_lo, diff_hi = _pp(d), _pp(lo), _pp(hi)
    return {
        "exposed": n_in,
        "wins": round(wins_in, 6),
        "win_rate": None if rate_in is None else round(rate_in, 6),
        "ci_low": None if ci_in is None else ci_in[0],
        "ci_high": None if ci_in is None else ci_in[1],
        "diff_vs_deck": diff,
        "diff_ci_low": diff_lo,
        "diff_ci_high": diff_hi,
        "rate_per_100_exposures": round((wins_in / n_in) * 100.0, 2) if n_in else None,
        "dimmed": n_in < dim_threshold,
    }


def sort_cards_by_ci_lower_bound(cards: Sequence[CardOutcome]) -> list[CardOutcome]:
    """Sort card outcomes by CI lower bound descending (measured cards first)."""

    def _key(row: CardOutcome) -> tuple[int, float, int, str]:
        status_rank = 0 if row.get("status") == "MEASURED" else 1
        diff_ci = row.get("difference_ci95_pp")
        ci_low: float | None = None
        if isinstance(diff_ci, list) and len(diff_ci) == 2 and isinstance(diff_ci[0], int | float):
            ci_low = float(diff_ci[0])
        else:
            splits = row.get("splits")
            if isinstance(splits, dict):
                opening = splits.get("opening_hand")
                if isinstance(opening, dict):
                    opening_ci_low = opening.get("ci_low")
                    if isinstance(opening_ci_low, int | float):
                        ci_low = float(opening_ci_low) * 100.0
        has_ci = 0 if ci_low is not None else 1
        return (
            status_rank,
            -(ci_low if ci_low is not None else -1e9),
            has_ci,
            str(row.get("card", "")),
        )

    return sorted(cards, key=_key)


def _card_row(
    card: str,
    *,
    total: int,
    total_wins: float,
    n_in: int,
    wins_in: float,
    seen_games: int,
    seen_wins: float,
    min_exposed: int,
    drawn_games: int = 0,
    drawn_wins: float = 0.0,
    played_games: int = 0,
    played_wins: float = 0.0,
    dim_threshold: int = DEFAULT_DIM_THRESHOLD,
) -> CardOutcome:
    n_not, wins_not = total - n_in, total_wins - wins_in
    rate_in = wins_in / n_in if n_in else None
    rate_not = wins_not / n_not if n_not else None
    ci_in = wilson_score_interval(wins_in, n_in) if n_in else None
    ci_not = wilson_score_interval(wins_not, n_not) if n_not else None
    diff: float | None = None
    diff_ci: list[float] | None = None
    if rate_in is not None and rate_not is not None:
        d, lo, hi = newcombe_difference(
            rate_in, wilson_unrounded(wins_in, n_in), rate_not, wilson_unrounded(wins_not, n_not)
        )
        diff, diff_ci = _pp(d), [_pp(lo), _pp(hi)]
    reasons = []
    if n_in < min_exposed:
        reasons.append(f"first-hand games {n_in} < {min_exposed}")
    if n_not < min_exposed:
        reasons.append(f"games without the card in the first hand {n_not} < {min_exposed}")
    return {
        "card": card,
        "status": "INSUFFICIENT_SAMPLE" if reasons else "MEASURED",
        "reason": "; ".join(reasons) or None,
        "games_total": total,
        "games_in_first_hand": n_in,
        "wins_in_first_hand": round(wins_in, 6),
        "games_not_in_first_hand": n_not,
        "wins_not_in_first_hand": round(wins_not, 6),
        "rate_in": None if rate_in is None else round(rate_in, 6),
        "rate_in_ci95": None if ci_in is None else list(ci_in),
        "rate_not": None if rate_not is None else round(rate_not, 6),
        "rate_not_ci95": None if ci_not is None else list(ci_not),
        "difference_pp": diff,
        "difference_ci95_pp": diff_ci,
        "secondary": {
            "games_seen_by_own_turn_3": seen_games,
            "wins_seen_by_own_turn_3": round(seen_wins, 6),
            "note": "NOT randomised: effect draws and mulligan bottoms depend on play",
        },
        "splits": {
            "opening_hand": _split_metrics(
                wins_in, n_in, total_wins, total, dim_threshold=dim_threshold
            ),
            "drawn": _split_metrics(
                drawn_wins, drawn_games, total_wins, total, dim_threshold=dim_threshold
            ),
            "played": _split_metrics(
                played_wins, played_games, total_wins, total, dim_threshold=dim_threshold
            ),
        },
    }


class MixedPilotError(ValueError):
    """One aggregate would count games of two pilots together (#1658).

    Since #1687 games of different fingerprints form different strata, so in the answer of a
    deck this is raised only inside "Pilot unbekannt", by logs that name different pilot versions.
    """


def pilot_identity(game: GameExposure) -> str | None:
    """The pilot a game was played with, as the mixing checks compare it (#1658).

    The fingerprint when the header names one (``fp:<sha256>``); otherwise the old version
    string, which a log without a fingerprint carries. The two never compare equal, so a game
    without a fingerprint is never counted together with one that has it.
    """
    fingerprint = game.get("pilot_fingerprint")
    if fingerprint:
        return f"fp:{fingerprint}"
    pilot = game.get("pilot")
    return pilot if isinstance(pilot, str) and pilot else None


def _distinct(values: Iterable[str | None]) -> list[str]:
    return sorted({v for v in values if v})


def empty_table(deck_id: str, *, min_exposed: int = DEFAULT_MIN_EXPOSED) -> CardOutcomeTable:
    return {
        "schema": SCHEMA,
        "status": "NO_GAMES",
        "deck_id": deck_id,
        "data_class": DATA_CLASS,
        "estimand": ESTIMAND,
        "min_exposed": min_exposed,
        "games_total": 0,
        "games_recorded": 0,
        "games_repeated": 0,
        "games_repeat_unchecked": 0,
        "games_skipped": 0,
        "games_skipped_unreadable": 0,
        "seats_without_opening_hand": 0,
        "duplicate_logs_ignored": 0,
        "multi_seat_games": 0,
        "comparisons": 0,
        "expected_chance_findings": 0.0,
        "draw_games": 0,
        "mulligans_taken": 0,
        "engine_commits": [],
        "bridge_jar_sha256s": [],
        "bridge_qualification_states": [],
        "covered_by_sealed_epoch": False,
        "pilots": [],
        "decision_policies": [],
        "seeds": 0,
        "pods": [],
        "commanders_excluded": [],
        "warnings": [],
        "cards": [],
        "exposure_bias_warning": EXPOSURE_BIAS_WARNING,
        "dim_threshold": DEFAULT_DIM_THRESHOLD,
    }


def split_repeats(games: Iterable[GameExposure]) -> tuple[list[GameExposure], int, int]:
    """The games without replays of an identical one (#2567): ``(games, repeats taken out,
    games that could not be checked)``. The first log of a game is the one kept."""
    kept: list[GameExposure] = []
    seen: set[str] = set()
    repeats = unchecked = 0
    for game in games:
        key = game.get("replay_key")
        if key is None:
            unchecked += 1
        elif key in seen:
            repeats += 1
            continue
        else:
            seen.add(key)
        kept.append(game)
    return kept, repeats, unchecked


def aggregate(
    exposures: Iterable[GameExposure],
    *,
    deck_id: str,
    min_exposed: int = DEFAULT_MIN_EXPOSED,
    allow_mixed: bool = False,
    games_skipped: int = 0,
    games_skipped_unreadable: int = 0,
    duplicate_logs_ignored: int = 0,
) -> CardOutcomeTable:
    """The card table of one deck. Mixed engine commits, bridge jars or pilots raise unless allowed."""
    table = empty_table(deck_id, min_exposed=min_exposed)
    table["games_skipped"] = games_skipped
    table["games_skipped_unreadable"] = games_skipped_unreadable
    table["duplicate_logs_ignored"] = duplicate_logs_ignored
    recorded = [g for g in exposures if own_seat(g, deck_id) is not None]
    games, repeated, unchecked = split_repeats(recorded)
    table["games_recorded"] = len(recorded)
    table["games_repeated"] = repeated
    table["games_repeat_unchecked"] = unchecked
    units: list[tuple[GameExposure, SeatExposure]] = []
    multi_seat = 0
    for game in games:
        own = sorted((s for s in game["seats"] if s["deck_id"] == deck_id), key=lambda s: s["seat"])
        units.append((game, own[0]))  # one seat per deck and game: the lowest
        multi_seat += len(own) > 1
    if not units:
        return table
    commits = _distinct(g["engine_commit"] for g, _ in units)
    bridge_shas = _distinct(g.get("bridge_jar_sha256") for g, _ in units)
    qual_states = _distinct(g.get("bridge_qualification_state") for g, _ in units)
    pilots = _distinct(pilot_identity(g) for g, _ in units)
    policies = _distinct(g["decision_policy"] for g, _ in units)
    warnings: list[str] = []
    for label, values in (
        ("engine commits", commits),
        ("bridge jar SHA-256 digests", bridge_shas),
        ("pilot versions", pilots),
        ("decision policies", policies),
    ):
        if len(values) > 1:
            if not allow_mixed:
                error = MixedPilotError if label == "pilot versions" else ValueError
                raise error(f"mixed {label} in one aggregate: {', '.join(values)}")
            warnings.append(f"mixed {label} pooled: {', '.join(values)}")
    if any(g["engine_commit"] is None for g, _ in units):
        warnings.append("some games carry no engine commit")
    if any(not g.get("bridge_jar_sha256") for g, _ in units):
        warnings.append("some games carry no bridge jar SHA-256")
    if BRIDGE_AHEAD in qual_states:
        warnings.append(
            "BRIDGE_AHEAD_OF_QUALIFICATION: bridge differs from sealed epoch; "
            "results are not covered by the sealed epoch"
        )
    commanders = sorted({name for _, s in units for name in s["commanders"]})
    commander_set = set(commanders)
    usable = [(g, s) for g, s in units if s["first_dealt_hand"] is not None]
    no_hand = len(units) - len(usable)
    total = len(usable)
    covered_by_sealed_epoch = bool(usable) and all(
        (g.get("covered_by_sealed_epoch") is True)
        and (g.get("bridge_qualification_state") == BRIDGE_ALIGNED)
        and bool(g.get("bridge_jar_sha256"))
        for g, _ in usable
    )
    total_wins = sum(s["win_credit"] for _, s in usable)
    n_in: Counter[str] = Counter()
    wins_in: defaultdict[str, float] = defaultdict(float)
    seen_n: Counter[str] = Counter()
    seen_w: defaultdict[str, float] = defaultdict(float)
    drawn_n: Counter[str] = Counter()
    drawn_w: defaultdict[str, float] = defaultdict(float)
    played_n: Counter[str] = Counter()
    played_w: defaultdict[str, float] = defaultdict(float)
    pods: Counter[tuple[str, ...]] = Counter()
    # The deck's own cards as any of these games shows them: a card cast from someone else's
    # deck is neither drawn nor played.
    deck_cards: set[str] = set()
    for _, seat in units:
        deck_cards.update(seat.get("owned_cards", []), seat.get("drawn_cards", []))
        deck_cards.update(seat["first_dealt_hand"] or [], seat["seen_by_own_turn_3"])
    for game, seat in usable:
        hand = set(seat["first_dealt_hand"] or []) - commander_set
        for card in hand:
            n_in[card] += 1
            wins_in[card] += seat["win_credit"]
        for card in set(seat["seen_by_own_turn_3"]) - commander_set:
            seen_n[card] += 1
            seen_w[card] += seat["win_credit"]
        drawn_src = seat.get("drawn_cards")
        drawn_set = set(drawn_src if drawn_src is not None else seat["seen_by_own_turn_3"])
        drawn_set |= deck_cards.intersection(seat.get("from_hand_cards", []))
        drawn_set -= commander_set
        for card in drawn_set:
            drawn_n[card] += 1
            drawn_w[card] += seat["win_credit"]
        played_src = seat.get("played_cards")
        if played_src is not None:
            for card in (set(played_src) & deck_cards) - commander_set:
                played_n[card] += 1
                played_w[card] += seat["win_credit"]
        pods[tuple(sorted(o["deck_id"] for o in game["seats"] if o["seat"] != seat["seat"]))] += 1
    names = sorted(set(n_in) | set(seen_n) | set(drawn_n) | set(played_n))
    table["status"] = "OK"
    table["games_total"] = total
    table["seats_without_opening_hand"] = no_hand
    table["draw_games"] = sum(1 for _, s in usable if s["result"] == "draw")
    table["mulligans_taken"] = sum(s["mulligans_taken"] for _, s in usable)
    table["engine_commits"] = commits
    table["bridge_jar_sha256s"] = bridge_shas
    table["bridge_qualification_states"] = qual_states
    table["covered_by_sealed_epoch"] = covered_by_sealed_epoch
    table["pilots"] = pilots
    table["decision_policies"] = policies
    table["seeds"] = len({g["seed"] for g, _ in usable if g["seed"] is not None})
    table["pods"] = [
        {"opponents": list(pod), "games": count}
        for pod, count in sorted(pods.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    table["commanders_excluded"] = commanders
    table["multi_seat_games"] = multi_seat
    if multi_seat:
        warnings.append(
            f"{multi_seat} game(s) seat this deck more than once: only the lowest seat is counted"
        )
    if duplicate_logs_ignored:
        warnings.append(
            f"{duplicate_logs_ignored} duplicate log(s) with an already counted game_id ignored"
        )
    if repeated:
        warnings.append(
            f"{repeated} of {len(recorded)} recorded games repeat an identical replay "
            "(same seed, decks, engine and pilot): not counted"
        )
    if unchecked and len(recorded) > 1:
        warnings.append(
            f"{unchecked} game(s) carry too little data and could not be checked for repeats: "
            "counted as separate games"
        )
    if no_hand:
        warnings.append(f"{no_hand} seat(s) without a recorded opening hand were left out")
    if total < math.ceil(min_exposed / EXPECTED_EXPOSURE):
        warnings.append(
            f"only {total} games: a typical card is in the first hand in about "
            f"{EXPECTED_EXPOSURE:.0%} of games, so few cards can reach {min_exposed} exposed games"
        )
    table["warnings"] = warnings
    rows = sort_cards_by_ci_lower_bound(
        [
            _card_row(
                card,
                total=total,
                total_wins=total_wins,
                n_in=n_in[card],
                wins_in=wins_in[card],
                seen_games=seen_n[card],
                seen_wins=seen_w[card],
                min_exposed=min_exposed,
                drawn_games=drawn_n[card],
                drawn_wins=drawn_w[card],
                played_games=played_n[card],
                played_wins=played_w[card],
            )
            for card in names
        ]
    )
    table["cards"] = rows
    table["comparisons"] = sum(1 for row in rows if row["status"] == "MEASURED")
    table["expected_chance_findings"] = round(CHANCE_RATE * table["comparisons"], 1)
    return table


# --- deck states (#1657) ----------------------------------------------------------------


def stand_of(seat: SeatExposure) -> str | None:
    """The deck state a seat is counted under, inside its deck id: its header hash.

    ``None`` is the stand "Stand unbekannt" (a log written before the header named a hash).
    """
    return seat.get("deck_hash")


def own_seat(game: GameExposure, deck_id: str) -> SeatExposure | None:
    """The seat of ``deck_id`` that counts in ``game``: the lowest, as in :func:`aggregate`."""
    own = sorted((s for s in game["seats"] if s["deck_id"] == deck_id), key=lambda s: s["seat"])
    return own[0] if own else None


def table_size_of(game: GameExposure) -> int | None:
    """The table size a game is counted under (#1683): the seats of its header, or None.

    ``None`` is the stratum "Tischgröße unbekannt"; it is never equal to a known size or to
    another unknown one.
    """
    return game.get("table_size")


def pilot_fingerprint_of(game: GameExposure) -> str | None:
    """The pilot fingerprint a game is counted under (#1687): the header's, or None.

    ``None`` is the stratum "Pilot unbekannt" (a log written before the header named a
    fingerprint); it is never equal to a known fingerprint or to another unknown one.
    """
    return game.get("pilot_fingerprint")


StratumValue = str | int | None


class StratumAxis(NamedTuple):
    """One axis of the stratification (#1683): how a game and a stratum table name its value.

    ``pooled`` axes may differ between strata that are combined stratified (the deck state);
    every other axis must be known and equal, or the strata are not combined. ``unknown`` is
    the label of the stratum whose value is missing, ``shown`` names a known value, ``field``
    is the key of the stratum table that carries the value. The pilot fingerprint (#1687) is one
    such entry, read by the same grouping and the same mixing check. ``number_contract`` and
    ``kartenauswertung.js`` name the axes in the same order; a test pins both to this list.
    """

    field: str
    label: str
    unknown: str
    of_game: Callable[[GameExposure, SeatExposure], StratumValue]
    of_table: Callable[[CardOutcomeTable], StratumValue]
    shown: Callable[[StratumValue], str]
    pooled: bool


STRATUM_AXES: tuple[StratumAxis, ...] = (
    StratumAxis(
        "deck_hash",
        "deck state",
        "Stand unbekannt",
        lambda _game, seat: stand_of(seat),
        lambda table: table.get("deck_hash"),
        lambda value: f"deck state {str(value)[:12]}",
        pooled=True,
    ),
    StratumAxis(
        "table_size",
        "table size",
        "Tischgröße unbekannt",
        lambda game, _seat: table_size_of(game),
        lambda table: table.get("table_size"),
        lambda value: f"{value} seat" if value == 1 else f"{value} seats",
        pooled=False,
    ),
    StratumAxis(
        "pilot_fingerprint",
        "pilot fingerprint",
        "Pilot unbekannt",
        lambda game, _seat: pilot_fingerprint_of(game),
        lambda table: table.get("pilot_fingerprint"),
        lambda value: f"pilot {str(value)[:12]}",
        pooled=False,
    ),
)
StratumKey = tuple[StratumValue, ...]


def _axis_list(labels: Sequence[str]) -> str:
    """ "both a and b", "all of a, b and c": the axes named in one phrase."""
    if len(labels) < 2:
        return "".join(labels)
    joined = f"{', '.join(labels[:-1])} and {labels[-1]}"
    return f"both {joined}" if len(labels) == 2 else f"all of {joined}"


def _and(labels: Sequence[str]) -> str:
    return labels[0] if len(labels) == 1 else f"{', '.join(labels[:-1])} and {labels[-1]}"


POOLING_METHOD = (
    f"stratified by {_and([a.label for a in STRATUM_AXES if a.pooled])} (one "
    f"{_and([a.label for a in STRATUM_AXES if not a.pooled])} only): Mantel-Haenszel risk "
    "difference (weights n_in*n_not/n per stand), 95 % Wald interval with the Sato variance; "
    "rates are given per stand only"
)


def stratum_of(game: GameExposure, seat: SeatExposure) -> StratumKey:
    """The stratum a seat is counted under, one value per entry of ``STRATUM_AXES``."""
    return tuple(axis.of_game(game, seat) for axis in STRATUM_AXES)


def stratum_label(table: CardOutcomeTable) -> str:
    """A stratum named for warnings: one part per axis, an unknown value by its label."""
    parts = []
    for axis in STRATUM_AXES:
        value = axis.of_table(table)
        parts.append(axis.unknown if value is None else axis.shown(value))
    return " · ".join(parts)


def _stratum_order(key: StratumKey) -> tuple[tuple[bool, int, str], ...]:
    """A total order over keys that may hold None, ints and strings: unknown values last."""
    return tuple(
        (v is None, v if isinstance(v, int) else 0, v if isinstance(v, str) else "") for v in key
    )


def _usable_counts(
    games: Iterable[GameExposure], deck_id: str, commander_set: set[str]
) -> tuple[
    int, float, Counter[str], defaultdict[str, float], Counter[str], defaultdict[str, float]
]:
    """Games, wins and per-card first-hand / seen counts of one stand (as :func:`aggregate`)."""
    total, total_wins = 0, 0.0
    n_in: Counter[str] = Counter()
    wins_in: defaultdict[str, float] = defaultdict(float)
    seen_n: Counter[str] = Counter()
    seen_w: defaultdict[str, float] = defaultdict(float)
    for game in games:
        seat = own_seat(game, deck_id)
        if seat is None or seat["first_dealt_hand"] is None:
            continue
        total += 1
        total_wins += seat["win_credit"]
        for card in set(seat["first_dealt_hand"]) - commander_set:
            n_in[card] += 1
            wins_in[card] += seat["win_credit"]
        for card in set(seat["seen_by_own_turn_3"]) - commander_set:
            seen_n[card] += 1
            seen_w[card] += seat["win_credit"]
    return total, total_wins, n_in, wins_in, seen_n, seen_w


def mantel_haenszel_difference(
    strata: Sequence[tuple[int, float, int, float]],
) -> tuple[float, float, float, int] | None:
    """Stratified risk difference over ``(n_in, wins_in, n_not, wins_not)`` per stratum.

    Mantel-Haenszel weights ``n_in * n_not / n``; the variance is Sato's estimator, which is
    the Wald variance for one stratum. Returns ``(difference, lower, upper, strata used)`` with
    95 % bounds, or None when no stratum has games on both sides. A stratum without games on
    one side has weight 0 and does not count as used.
    """
    sum_w = sum_dw = sum_p = sum_q = 0.0
    used = 0
    for n1, y1, n0, y0 in strata:
        n = n1 + n0
        if n1 <= 0 or n0 <= 0:
            continue
        used += 1
        sum_w += n1 * n0 / n
        sum_dw += (y1 * n0 - y0 * n1) / n
        sum_p += (n1 * n1 * y0 - n0 * n0 * y1 + n1 * n0 * (n0 - n1) / 2.0) / (n * n)
        sum_q += (y1 * (n0 - y0) + y0 * (n1 - y1)) / (2.0 * n)
    if not used:
        return None
    d = sum_dw / sum_w
    spread = 1.95996 * math.sqrt(max(0.0, (d * sum_p + sum_q) / (sum_w * sum_w)))
    return d, max(-1.0, d - spread), min(1.0, d + spread), used


def _pooled_row(
    card: str,
    per_stand: Sequence[tuple[int, float, int, float, int, float]],
    *,
    min_exposed: int,
) -> CardOutcome:
    """One card over several stands: counts are n/N sums, the difference only stratified.

    Only stands with games on both sides (weight > 0) enter the counts and the threshold: a
    stand where the card was never (or always) in the first hand adds nothing to the
    difference, so it adds nothing to n/N either. A stand with a rate of 0 or 1 on one side
    makes the Wald interval too narrow at the edge; such a row is ``INSUFFICIENT_SAMPLE``
    (never ranked) with that reason, its numbers kept for inspection.
    """
    used = [row for row in per_stand if 0 < row[2] < row[0]]
    total = sum(row[0] for row in used)
    n_in = sum(row[2] for row in used)
    wins_in = sum(row[3] for row in used)
    wins_total = sum(row[1] for row in used)
    strata = [(ni, wi, n - ni, w - wi) for n, w, ni, wi, _sn, _sw in used]
    pooled = mantel_haenszel_difference(strata)
    n_not = total - n_in
    reasons = []
    if n_in < min_exposed:
        reasons.append(f"first-hand games {n_in} < {min_exposed}")
    if n_not < min_exposed:
        reasons.append(f"games without the card in the first hand {n_not} < {min_exposed}")
    if pooled is None:
        reasons.append("no deck state has games with and without the card in the first hand")
    elif any(y1 in (0, n1) or y0 in (0, n0) for n1, y1, n0, y0 in strata):
        reasons.append(
            "a deck state has a win share of 0 or 1 on one side: the stratified interval "
            "would be too narrow there (too uncertain)"
        )
    return {
        "card": card,
        "status": "INSUFFICIENT_SAMPLE" if reasons else "MEASURED",
        "reason": "; ".join(reasons) or None,
        "games_total": total,
        "games_in_first_hand": n_in,
        "wins_in_first_hand": round(wins_in, 6),
        "games_not_in_first_hand": n_not,
        "wins_not_in_first_hand": round(wins_total - wins_in, 6),
        # rates of different stands are never added: they are given per stand only
        "rate_in": None,
        "rate_in_ci95": None,
        "rate_not": None,
        "rate_not_ci95": None,
        "difference_pp": None if pooled is None else _pp(pooled[0]),
        "difference_ci95_pp": None if pooled is None else [_pp(pooled[1]), _pp(pooled[2])],
        "secondary": {
            "games_seen_by_own_turn_3": sum(row[4] for row in per_stand),
            "wins_seen_by_own_turn_3": round(sum(row[5] for row in per_stand), 6),
            "note": "NOT randomised: effect draws and mulligan bottoms depend on play",
        },
        "strata": 0 if pooled is None else pooled[3],
    }


def _pod_set(table: CardOutcomeTable) -> tuple[tuple[str, ...], ...]:
    return tuple(sorted(tuple(pod["opponents"]) for pod in table["pods"]))


def _differing_axes(
    stands: Sequence[CardOutcomeTable],
) -> list[tuple[StratumAxis, list[StratumValue]]]:
    """Every axis that must be equal but differs between the strata, in ``STRATUM_AXES``
    order, each with its values in order (numbers numerically)."""
    out = []
    for axis in STRATUM_AXES:
        seen = {axis.of_table(stand) for stand in stands}
        if not axis.pooled and len(seen) > 1:
            out.append((axis, sorted(seen, key=lambda v: _stratum_order((v,)))))
    return out


def _value_text(value: StratumValue) -> str:
    """A value in a reason: a number as it is, a hash by its first 12 digits."""
    return str(value)[:12] if isinstance(value, str) else str(value)


def _not_poolable(stands: Sequence[CardOutcomeTable]) -> str | None:
    """Why the strata of one deck may not be combined, or None when they may.

    An unknown value is never equal to another unknown value: a stratum with an unknown axis
    (deck state, table size, pilot fingerprint), or whose games (or some of them) carry no
    engine commit, bridge jar, pilot or decision policy is not pooled. Strata are combined only
    across deck states: every other axis of ``STRATUM_AXES`` (table size, pilot fingerprint)
    must be equal; that is checked first, so the reason names every differing axis even when
    the pod sets differ as well.
    """
    for stand in stands:
        axes = [f"{axis.label} unknown" for axis in STRATUM_AXES if axis.of_table(stand) is None]
        if axes:
            return f"a stratum has {'; '.join(axes)}: unknown is not equal, not pooled"
    differing = _differing_axes(stands)
    if differing:
        named = " and ".join(
            f"{axis.label} ({', '.join(_value_text(v) for v in seen)})" for axis, seen in differing
        )
        return f"the strata differ in {named}: never combined, not pooled"
    for stand in stands:
        unknown = [
            label
            for label, values in (
                ("engine commit", stand["engine_commits"]),
                ("bridge jar SHA-256", stand["bridge_jar_sha256s"]),
                ("pilot version", stand["pilots"]),
                ("decision policy", stand["decision_policies"]),
            )
            if not values
        ]
        unknown += [w for w in stand["warnings"] if w.startswith("some games carry no")]
        if unknown:
            return (
                f"a deck state has unknown provenance ({'; '.join(unknown)}): "
                "unknown is not equal, not pooled"
            )
    for label, values in (
        ("engine commit", [tuple(t["engine_commits"]) for t in stands]),
        ("bridge jar SHA-256", [tuple(t["bridge_jar_sha256s"]) for t in stands]),
        ("pilot version", [tuple(t["pilots"]) for t in stands]),
        ("decision policy", [tuple(t["decision_policies"]) for t in stands]),
    ):
        if any(len(v) > 1 for v in values) or len(set(values)) > 1:
            return f"the deck states differ in {label} (or mix it): not pooled"
    if len({_pod_set(stand) for stand in stands}) > 1:
        return "the deck states were played against different pod sets: not pooled"
    return None


def _stand_table(
    games: list[GameExposure],
    *,
    deck_id: str,
    key: StratumKey,
    min_exposed: int,
    allow_mixed: bool,
) -> CardOutcomeTable:
    table = aggregate(games, deck_id=deck_id, min_exposed=min_exposed, allow_mixed=allow_mixed)
    fields = cast(dict[str, object], table)
    for axis, value in zip(STRATUM_AXES, key, strict=True):
        fields[axis.field] = value  # every axis value of the stratum, None when unknown
    revisions = (own_seat(game, deck_id) for game in games)
    table["revision_ids"] = _distinct(seat.get("revision_id") for seat in revisions if seat)
    return table


def _cohort_key(key: StratumKey) -> StratumKey:
    """The values of the axes that must be equal (table size, pilot fingerprint): strata that
    share them may be combined, strata that differ in them never are (#1694, #1687)."""
    return tuple(v for axis, v in zip(STRATUM_AXES, key, strict=True) if not axis.pooled)


def cohort_label(table: CardOutcomeTable) -> str:
    """A cohort named for the text view: one part per axis that must be equal."""
    parts = []
    for axis in STRATUM_AXES:
        if not axis.pooled:
            value = axis.of_table(table)
            parts.append(axis.unknown if value is None else axis.shown(value))
    return " · ".join(parts)


def _combined(
    groups: Sequence[list[GameExposure]],
    stands: Sequence[CardOutcomeTable],
    *,
    deck_id: str,
    min_exposed: int,
) -> CardOutcomeTable:
    """The known strata ``stands`` (games ``groups``) as one table: one stratum as it is,
    several combined stratified only when :func:`_not_poolable` finds nothing; otherwise no
    card rows (``NOT_POOLED``) and the reason. Carries ``pooling``, ``strata``, ``stands``,
    the value of every axis that is the same for all strata and their named warnings."""
    if len(stands) == 1:
        top = cast(CardOutcomeTable, dict(stands[0]))
        pooling: Pooling = {"status": "SINGLE_STAND", "reason": None, "method": None}
    elif not stands:
        top = empty_table(deck_id, min_exposed=min_exposed)
        named = _axis_list([f"the {axis.label}" for axis in STRATUM_AXES])
        pooling = {
            "status": "NO_KNOWN_STAND",
            "reason": f"no game names {named} of this deck",
            "method": None,
        }
    else:
        top = _pooled_table(groups, stands, deck_id=deck_id, min_exposed=min_exposed)
        reason = _not_poolable(stands)
        pooling = {
            "status": "NOT_POOLED" if reason else "POOLED",
            "reason": reason,
            "method": None if reason else POOLING_METHOD,
        }
        differing = _differing_axes(stands) if reason else []
        if differing and reason and reason.startswith("the strata differ in"):
            pooling["differing_axis"] = differing[0][0].field
            pooling["differing_values"] = differing[0][1]
            pooling["differing_axes"] = [
                {"field": axis.field, "values": values} for axis, values in differing
            ]
        if reason:
            top["status"] = "NOT_POOLED"
            top["cards"] = []
            top["comparisons"] = 0
            top["expected_chance_findings"] = 0.0
    fields = cast(dict[str, object], top)
    for axis in STRATUM_AXES:
        values = {axis.of_table(stand) for stand in stands}
        fields[axis.field] = values.pop() if len(values) == 1 else None
    top["revision_ids"] = _distinct(r for stand in stands for r in stand.get("revision_ids", []))
    top["strata"] = len(stands)
    top["pooling"] = pooling
    top["stands"] = list(stands)
    warnings = list(top["warnings"])
    if len(stands) > 1:
        # a table of several strata repeats every stratum's own warnings, named
        for stand in stands:
            warnings += [f"{stratum_label(stand)}: {w}" for w in stand["warnings"]]
    top["warnings"] = warnings
    return top


def stand_tables(
    exposures: Iterable[GameExposure],
    *,
    deck_id: str,
    min_exposed: int = DEFAULT_MIN_EXPOSED,
    allow_mixed: bool = False,
    games_skipped: int = 0,
    games_skipped_unreadable: int = 0,
    duplicate_logs_ignored: int = 0,
    played_games: int | None = None,
    games_cohort_unknown: int | None = None,
    played_finished: int | None = None,
) -> CardOutcomeTable:
    """The card answer for one deck, counted per stratum (deck state #1657, table size #1683,
    pilot fingerprint #1687).

    ``stands`` holds one :func:`aggregate` table per stratum whose every axis is known (a
    ``deck_hash``, a ``table_size`` and a ``pilot_fingerprint``); ``unknown_strata`` holds one
    table per stratum with an unknown axis ("Stand unbekannt", "Tischgröße unbekannt", "Pilot
    unbekannt"), each with its own n/N, never added to a known stratum. The top level counts
    the known strata only: one is shown as it is; several are combined only stratified
    (``strata`` = number of known strata, rows from :func:`mantel_haenszel_difference`) and only
    when table size, pilot fingerprint, engine, bridge jar, pilot, decision policy and pod set
    agree; otherwise the top level carries no card rows (``NOT_POOLED``) and a reason. Mixed
    values inside one stratum raise as in :func:`aggregate` unless allowed; since a stratum
    holds one fingerprint, mixed pilots can only raise inside "Pilot unbekannt".

    ``cohorts`` (#1694): when the known strata differ in an axis that must be equal (table
    size, pilot fingerprint), one table per value of those axes, built by the same rules from
    its own strata only; the strata of one cell are thus still combined stratified, and two
    cells never share a table. Empty when all known strata share those values.

    ``played_cohort`` (#1662) names ``played_games`` (logs with a human seat naming the deck)
    and ``games_cohort_unknown`` apart; ``exposures`` must hold simulated games only (as
    :func:`load_exposures` gives them). ``None`` (not read) stays "unbekannt", never 0.
    """
    groups: dict[StratumKey, list[GameExposure]] = {}
    for game in exposures:
        seat = own_seat(game, deck_id)
        if seat is not None:
            groups.setdefault(stratum_of(game, seat), []).append(game)
    counted = {key: split_repeats(games)[0] for key, games in groups.items()}
    known = sorted(
        (key for key in groups if all(v is not None for v in key)),
        key=lambda k: (-len(counted[k]), _stratum_order(k)),
    )
    apart = sorted((key for key in groups if key not in known), key=_stratum_order)

    def table_of(key: StratumKey) -> CardOutcomeTable:
        return _stand_table(
            groups[key], deck_id=deck_id, key=key, min_exposed=min_exposed, allow_mixed=allow_mixed
        )

    tables = {key: table_of(key) for key in known}
    stands = [tables[key] for key in known]
    unknown = [table_of(key) for key in apart]
    top = _combined(
        [counted[key] for key in known], stands, deck_id=deck_id, min_exposed=min_exposed
    )
    by_cohort: dict[StratumKey, list[StratumKey]] = {}
    for key in known:
        by_cohort.setdefault(_cohort_key(key), []).append(key)
    cohorts: list[CardOutcomeTable] = []
    if len(by_cohort) > 1:
        for cohort in sorted(by_cohort, key=_stratum_order):
            keys = by_cohort[cohort]
            cohorts.append(
                _combined(
                    [counted[key] for key in keys],
                    [tables[key] for key in keys],
                    deck_id=deck_id,
                    min_exposed=min_exposed,
                )
            )
    top["games_skipped"] = games_skipped
    top["games_skipped_unreadable"] = games_skipped_unreadable
    top["duplicate_logs_ignored"] = duplicate_logs_ignored
    top["unknown_strata"] = unknown
    top["cohorts"] = cohorts
    top["played_cohort"] = played_cohort(played_games, games_cohort_unknown, played_finished)
    warnings = list(top["warnings"])
    for table in unknown:
        warnings += [f"{stratum_label(table)}: {w}" for w in table["warnings"]]
    if duplicate_logs_ignored:
        warnings.append(
            f"{duplicate_logs_ignored} duplicate log(s) with an already counted game_id ignored"
        )
    for axis in STRATUM_AXES:
        missing = sum(t["games_total"] for t in unknown if axis.of_table(t) is None)
        if missing:
            warnings.append(
                f"{missing} game(s) without a {axis.label} ({axis.unknown}) are shown apart and "
                f"never added to a known {axis.label}"
            )
    reason = top["pooling"]["reason"]
    if reason:
        warnings.append(reason)
    if played_games:
        warnings.append(
            f"{played_games} game(s) with a human seat ({COHORT_PLAYED}) name this deck: "
            "a separate cohort, never counted in any figure here"
        )
    if games_cohort_unknown:
        warnings.append(
            f"{games_cohort_unknown} game(s) of unreadable cohort name this deck: counted "
            "in neither cohort (fail-closed)"
        )
    top["warnings"] = warnings
    return top


PLAYED_SOURCE = "Studio-Spielprotokolle mit Mensch-Sitz (human_seats im Kopf)"


def played_cohort(
    games: int | None, games_cohort_unknown: int | None, games_finished: int | None = None
) -> PlayedCohort:
    """The ``played_cohort`` entry of an answer (#1662): n of its own, never a simulation n."""
    return {
        "data_class": COHORT_PLAYED,
        "games": games,
        "games_finished": games_finished if games is not None else None,
        "games_cohort_unknown": games_cohort_unknown,
        "source": PLAYED_SOURCE,
        "counted_in_simulation": False,
    }


def _pooled_table(
    groups: Sequence[list[GameExposure]],
    stands: Sequence[CardOutcomeTable],
    *,
    deck_id: str,
    min_exposed: int,
) -> CardOutcomeTable:
    """The top level over several known stands: n/N sums and stratified card rows."""
    table = empty_table(deck_id, min_exposed=min_exposed)
    commanders = sorted({name for stand in stands for name in stand["commanders_excluded"]})
    counts = [_usable_counts(games, deck_id, set(commanders)) for games in groups]
    names = sorted({card for c in counts for card in (*c[2], *c[4])})
    rows = [
        _pooled_row(
            card,
            [(c[0], c[1], c[2][card], c[3][card], c[4][card], c[5][card]) for c in counts],
            min_exposed=min_exposed,
        )
        for card in names
    ]
    pods: Counter[tuple[str, ...]] = Counter()
    for stand in stands:
        for pod in stand["pods"]:
            pods[tuple(pod["opponents"])] += pod["games"]
    total = sum(stand["games_total"] for stand in stands)
    table["status"] = "OK" if total else "NO_GAMES"
    table["games_total"] = total
    table["games_recorded"] = sum(t["games_recorded"] for t in stands)
    table["games_repeated"] = sum(t["games_repeated"] for t in stands)
    table["games_repeat_unchecked"] = sum(t["games_repeat_unchecked"] for t in stands)
    table["seats_without_opening_hand"] = sum(t["seats_without_opening_hand"] for t in stands)
    table["draw_games"] = sum(t["draw_games"] for t in stands)
    table["mulligans_taken"] = sum(t["mulligans_taken"] for t in stands)
    table["multi_seat_games"] = sum(t["multi_seat_games"] for t in stands)
    table["engine_commits"] = _distinct(v for t in stands for v in t["engine_commits"])
    table["bridge_jar_sha256s"] = _distinct(v for t in stands for v in t["bridge_jar_sha256s"])
    table["bridge_qualification_states"] = _distinct(
        v for t in stands for v in t["bridge_qualification_states"]
    )
    table["pilots"] = _distinct(v for t in stands for v in t["pilots"])
    table["decision_policies"] = _distinct(v for t in stands for v in t["decision_policies"])
    table["covered_by_sealed_epoch"] = all(stand["covered_by_sealed_epoch"] for stand in stands)
    table["seeds"] = len({g["seed"] for games in groups for g in games if g["seed"] is not None})
    table["pods"] = [
        {"opponents": list(pod), "games": count}
        for pod, count in sorted(pods.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    table["commanders_excluded"] = commanders
    warnings: list[str] = []
    if total < math.ceil(min_exposed / EXPECTED_EXPOSURE):
        warnings.append(
            f"only {total} games: a typical card is in the first hand in about "
            f"{EXPECTED_EXPOSURE:.0%} of games, so few cards can reach {min_exposed} exposed games"
        )
    table["warnings"] = warnings
    table["cards"] = rows
    table["comparisons"] = sum(1 for row in rows if row["status"] == "MEASURED")
    table["expected_chance_findings"] = round(CHANCE_RATE * table["comparisons"], 1)
    return table


def ranked(table: CardOutcomeTable) -> Ranking:
    """MEASURED cards by the lower bound of the difference interval (best first), ties by name.

    Every other card is returned unranked with its reason; nothing is scored for it.
    """
    measured: list[CardOutcome] = []
    unranked: list[UnrankedCard] = []
    for row in table["cards"]:
        ci = row["difference_ci95_pp"]
        if row["status"] == "MEASURED" and ci is not None:
            measured.append(row)
        else:
            unranked.append({"card": row["card"], "status": row["status"], "reason": row["reason"]})
    measured.sort(key=lambda r: (-(r["difference_ci95_pp"] or [0.0])[0], r["card"]))
    return {"ranked": measured, "unranked": unranked}


def outcomes_for_folder(
    games_dir: str | Path,
    *,
    deck_id: str,
    min_exposed: int = DEFAULT_MIN_EXPOSED,
    allow_mixed: bool = False,
) -> CardOutcomeTable:
    """Read a games folder and build the answer of one deck, per deck state (``stand_tables``)."""
    report = load_exposures(games_dir)
    return stand_tables(
        report["exposures"],
        deck_id=deck_id,
        min_exposed=min_exposed,
        allow_mixed=allow_mixed,
        games_skipped=report["skipped_with_deck"].get(deck_id, 0),
        games_skipped_unreadable=report["skipped_unreadable"],
        duplicate_logs_ignored=report["duplicate_logs"],
        played_games=report["played_with_deck"].get(deck_id, 0),
        games_cohort_unknown=report["cohort_unknown_with_deck"].get(deck_id, 0),
        played_finished=report["played_finished_with_deck"].get(deck_id, 0),
    )


def deck_ids_in(report: LoadReport) -> list[str]:
    """Every deck id that sits in the folder's logs, at any seat, sorted.

    Finished games contribute the decks of all their seats; skipped (unfinished or
    failed) games contribute the deck ids of their headers, so a deck whose games all
    failed is still listed — with a ``NO_GAMES`` table, never silently absent (#1267).
    A deck named only by games with a human seat or of unreadable cohort is listed as well,
    with those games apart (#1662).
    """
    ids = {seat["deck_id"] for game in report["exposures"] for seat in game["seats"]}
    return sorted(
        ids
        | set(report["skipped_with_deck"])
        | set(report["played_with_deck"])
        | set(report["cohort_unknown_with_deck"])
    )


def outcomes_for_all_decks(
    games_dir: str | Path,
    *,
    min_exposed: int = DEFAULT_MIN_EXPOSED,
    allow_mixed: bool = False,
) -> dict[str, CardOutcomeTable]:
    """The card table of every deck in the folder, keyed by deck id (#1267 point 1).

    Every seat of every game is data: the folder is read once and each deck that sits
    in the logs — the Owner's deck, the opponents, the precons — gets the same table a
    single-deck call would build, including the rule that a deck seated twice in one
    game counts once (its lowest seat, as in :func:`aggregate`).
    """
    report = load_exposures(games_dir)
    return {
        deck_id: stand_tables(
            report["exposures"],
            deck_id=deck_id,
            min_exposed=min_exposed,
            allow_mixed=allow_mixed,
            games_skipped=report["skipped_with_deck"].get(deck_id, 0),
            games_skipped_unreadable=report["skipped_unreadable"],
            duplicate_logs_ignored=report["duplicate_logs"],
            played_games=report["played_with_deck"].get(deck_id, 0),
            games_cohort_unknown=report["cohort_unknown_with_deck"].get(deck_id, 0),
            played_finished=report["played_finished_with_deck"].get(deck_id, 0),
        )
        for deck_id in deck_ids_in(report)
    }


def _fmt(value: float | None, scale: float = 1.0) -> str:
    return "-" if value is None else f"{value * scale:5.1f}"


def format_table(table: CardOutcomeTable, *, limit: int = 15) -> str:
    """Compact text view: header counts, top and bottom measured cards, unmeasured counts."""
    ranking = ranked(table)
    bridge_shas = ", ".join(s[:12] for s in table.get("bridge_jar_sha256s", [])) or "-"
    sealed = "yes" if table.get("covered_by_sealed_epoch") else "NO"
    lines = [
        f"{table['deck_id']}  [{table['data_class']}]  status {table['status']}",
        f"games {table['games_total']}  skipped {table['games_skipped']} "
        f"(+{table['games_skipped_unreadable']} unreadable)  draws {table['draw_games']}  "
        f"mulligans {table['mulligans_taken']}  seeds {table['seeds']}  "
        f"pods {len(table['pods'])}  min_exposed {table['min_exposed']}",
        f"engine {', '.join(c[:10] for c in table['engine_commits']) or '-'}  "
        f"bridge {bridge_shas}  sealed {sealed}  "
        f"pilots {', '.join(table['pilots']) or '-'}",
        f"measured {len(ranking['ranked'])}  unmeasured (INSUFFICIENT_SAMPLE) "
        f"{len(ranking['unranked'])}",
    ]
    if "strata" in table:
        pooling = table.get("pooling")
        lines.append(
            f"strata ({' x '.join(axis.label for axis in STRATUM_AXES)}) {table['strata']} "
            f"({pooling['status'] if pooling else '-'})"
        )
        for stand in table.get("stands", []):
            lines.append(
                f"  {stratum_label(stand)}  games {stand['games_total']}  "
                f"revisions {', '.join(stand.get('revision_ids', [])) or '-'}"
            )
        for apart in table.get("unknown_strata", []):
            lines.append(
                f"  {stratum_label(apart)}  games {apart['games_total']}, apart, never added"
            )
    played = table.get("played_cohort")
    if played is not None:
        # #1662: its own n, never added to the games above; None is unknown, never 0
        def _n(value: int | None) -> str:
            return "unknown" if value is None else str(value)

        lines.append(
            f"{played['data_class']} (human seat) games {_n(played['games'])} "
            f"(ended {_n(played['games_finished'])})  "
            f"cohort unknown {_n(played['games_cohort_unknown'])}  apart, never counted above"
        )
    lines.append(
        f"{table['comparisons']} cards compared at 95 %: about "
        f"{table['expected_chance_findings']} will look different from 0 by chance; treat the "
        "ends of the list as hypotheses to re-test, not as verdicts"
    )
    lines += [f"WARNING {w}" for w in table["warnings"]]
    lines += _ranked_lines(ranking["ranked"], limit)
    for cohort in table.get("cohorts", []):
        # one table per table size (#1694), each from its own strata only, never one sum
        pooling = cohort.get("pooling")
        cohort_ranking = ranked(cohort)
        lines.append(
            f"cohort {cohort_label(cohort)}: strata {cohort.get('strata', 0)} "
            f"({pooling['status'] if pooling else '-'})  games {cohort['games_total']}  "
            f"measured {len(cohort_ranking['ranked'])}  unmeasured (INSUFFICIENT_SAMPLE) "
            f"{len(cohort_ranking['unranked'])}"
        )
        if pooling and pooling["reason"]:
            lines.append(f"  not pooled: {pooling['reason']}")
        lines += [f"  {line}" for line in _ranked_lines(cohort_ranking["ranked"], limit)]
    return "\n".join(lines)


def _ranked_lines(rows: Sequence[CardOutcome], limit: int) -> list[str]:
    shown = list(rows[:limit]) + list(rows[limit:][-limit:])
    lines = ["card (diff pp [lower, upper], in/not games)"] if shown else []
    for row in shown:
        ci = row["difference_ci95_pp"] or [0.0, 0.0]
        lines.append(
            f"  {row['card'][:36]:36} {_fmt(row['difference_pp'])} "
            f"[{ci[0]:6.1f}, {ci[1]:6.1f}]  {row['games_in_first_hand']}/"
            f"{row['games_not_in_first_hand']}"
        )
    return lines
