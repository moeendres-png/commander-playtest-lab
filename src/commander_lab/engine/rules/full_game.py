from __future__ import annotations

import contextlib
import errno
import hashlib
import io
import json
import math
import os
import queue
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import uuid
import weakref
from collections import Counter, deque
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol, TextIO, TypedDict, cast

from pydantic import Field, model_validator

from commander_lab.agents import build_pilot
from commander_lab.agents.card_knowledge import (
    assert_catalog_ready,
    card_facts,
    is_basic_land_name,
)
from commander_lab.candidates.models import FutureXmageScenario
from commander_lab.cards.normalize import oracle_lookup_key
from commander_lab.engine.rules.base import resolve_engine_working_directory
from commander_lab.engine.rules.failure_privacy import (
    redacted_summary,
)
from commander_lab.models import (
    ENGINE_PROTOCOL_VERSION,
    EngineProtocolResponse,
    RulesDeckInput,
)
from commander_lab.semantic_replay.canonicalization import canonical_hash
from commander_lab.semantic_replay.tape_helpers import (
    deck_content_digest,
    selected_fingerprints_for_response,
)
from commander_lab.storage.command_line import parse_command_text
from commander_lab.storage.hashing import sha256_value

from .full_game_pilot import ExternalPilotDecisionPolicy
from .full_game_pilot.common import (
    _XMAGE_SHORT_ID_AFTER_CLOSE_RE,
    _XMAGE_SHORT_ID_APPENDED_RE,
    FULL_GAME_DECISION_PROTOCOL_VERSION,
    FULL_GAME_EVIDENCE_CLASS,
    FULL_GAME_LANE,
    FULL_GAME_SHUTDOWN_ALREADY_EXITED,
    FULL_GAME_SHUTDOWN_FORCED_KILL,
    FULL_GAME_SHUTDOWN_GRACEFUL,
    FULL_GAME_SHUTDOWN_UNACKED_EXIT,
    XMAGE_FULL_GAME_COMMAND_ENV,
    XMAGE_JVM_FLAGS_ENV,
    FullGameConformanceError,
    FullGamePilotBinding,
    FullGameProtocolError,
    _RuntimePilot,
    _StrictModel,
    mana_payment_fit,
    public_full_game_errors,
)
from .full_game_pilot.tactics import ProbeRefused
from .wire_types import (
    BridgeRequestEnvelope,
    CapabilitiesWire,
    FullGameDeckPayload,
    FullGameLaneWire,
    FullGameResultWire,
    ProviderIdentityWire,
    SemanticEventWire,
    SemanticOutcomeWire,
    SemanticTranscript,
    StartEngineWire,
)


class FullGameCancelled(FullGameConformanceError):
    """The caller stopped a game before it was created (``should_stop`` of ``create_game``)."""


VALID_RANGE_OF_INFLUENCE: frozenset[str] = frozenset({"ALL", "ONE", "TWO"})
MAX_FREE_MULLIGANS = 7


def normalize_table_options(
    free_mulligans: int | None = None,
    range_of_influence: str | None = None,
) -> tuple[int | None, str | None]:
    """Validate optional XMage table overrides for ``create_full_game`` (Refs #2100).

    ``None`` leaves the Rules Core's own Commander default intact (0 free mulligans for 2 seats,
    1 for 3+ seats; range of influence ``ALL``). Invalid overrides fail closed with ``ValueError``.
    """
    norm_free: int | None = None
    if free_mulligans is not None:
        if isinstance(free_mulligans, bool) or not isinstance(free_mulligans, int):
            raise ValueError("free_mulligans must be an integer between 0 and 7")
        if free_mulligans < 0 or free_mulligans > MAX_FREE_MULLIGANS:
            raise ValueError(f"free_mulligans must be between 0 and {MAX_FREE_MULLIGANS}")
        norm_free = free_mulligans
    norm_roi: str | None = None
    if range_of_influence is not None:
        if not isinstance(range_of_influence, str):
            raise ValueError("range_of_influence must be one of ALL, ONE, TWO")
        candidate = range_of_influence.strip().upper()
        if candidate not in VALID_RANGE_OF_INFLUENCE:
            raise ValueError("range_of_influence must be one of ALL, ONE, TWO")
        norm_roi = candidate
    return norm_free, norm_roi


class FullGameClaimBasis(_StrictModel):
    """What each boolean claim of a full-game result actually rests on (C3).

    The boolean fields of :class:`FullGameConformanceResult` are fixed by the
    lane's design, not measured per game. This record keeps the declaration
    and the observation apart so no consumer reads a design constant as
    runtime evidence:

    * ``OBSERVED``: measured in this run (decision count, terminal state,
      graceful shutdown);
    * ``CODE_DERIVED``: enforced by fail-closed code on every path of this
      run (rules/decision authority, no discretionary fallback), not
      separately measured;
    * ``DECLARED_NOT_OBSERVED``: the lane's contract, with no runtime probe in
      this run (per-actor hidden-information channels);
    * ``NOT_CLAIMED``: explicitly not claimed (bit-exact replay).
    """

    decision_count: Literal["OBSERVED"] = "OBSERVED"
    terminal: Literal["OBSERVED"] = "OBSERVED"
    shutdown_disposition: Literal["OBSERVED"] = "OBSERVED"
    xmage_rules_authority: Literal["CODE_DERIVED"] = "CODE_DERIVED"
    commander_lab_pilot_decision_authority: Literal["CODE_DERIVED"] = "CODE_DERIVED"
    fallback_used: Literal["CODE_DERIVED"] = "CODE_DERIVED"
    # OBSERVED only when the run audited at least one decision frame (C2).
    hidden_information_actor_scoped: Literal["OBSERVED", "DECLARED_NOT_OBSERVED"] = (
        "DECLARED_NOT_OBSERVED"
    )
    bit_exact_replay_validated: Literal["NOT_CLAIMED"] = "NOT_CLAIMED"


class FullGameHiddenInformationAudit(_StrictModel):
    """Per-frame runtime audit of the actor-scoped observation (C2).

    Every decision frame the engine publishes carries the actor's principal-
    scoped state. The audit checks that exactly one row is the actor's, that
    it is the frame's actor, and that another player's row carries no private
    key (hand, mana pool, land plays) and no key outside the redactor's public
    set, unless the engine itself marked that row visible to this principal
    (control, CR 723.4). A frame that breaks this ends the run fail closed; the
    counts below describe a run that passed every frame.
    """

    frames_audited: int = Field(default=0, ge=0)
    non_actor_rows_audited: int = Field(default=0, ge=0)
    non_actor_rows_engine_visible: int = Field(default=0, ge=0)


_PRIVATE_ROW_KEYS = ("hand", "mana_pool", "land_plays_remaining")

# Every key the bridge's state redactor (XmageFullGameStateRedactor, player rows) puts on a row
# that another principal may see. The engine gates the content of some of them itself
# (granted_library only inside a Rules-entitled look, face-down exile and permanents only for an
# entitled viewer), so the audit pins the key set, not those contents. A key outside this set on
# another principal's row is a leak or an unreviewed new field: the run ends fail closed and the
# set is extended only together with the redactor.
_PUBLIC_ROW_KEYS = frozenset(
    {
        "player_id",
        "seat",
        "life",
        "poison_counters",
        "hand_count",
        "library_count",
        "graveyard_count",
        "has_lost",
        "has_won",
        "is_actor",
        "battlefield",
        "graveyard",
        "command",
        "exile_count",
        "exile",
        "private_state_visible",
        "granted_library",
        "library_top_revealed",
        "in_range",
        "loss_reason",
        "placement",
    }
)
_ROW_KEY_NAME = re.compile(r"[a-z_]{1,40}")


def audit_actor_scoped_frame(decision: dict[str, Any]) -> tuple[int, int, list[str]]:
    """Audit one decision frame; returns (non_actor_rows, engine_visible_rows, violations).

    Violations name seats and keys only, never card identities.
    """
    state = decision.get("pilot_state")
    if not isinstance(state, dict) or not isinstance(state.get("players"), list):
        return 0, 0, ["frame carries no principal-scoped player state"]
    players = [p for p in state["players"] if isinstance(p, dict)]
    actor_rows = [p for p in players if p.get("is_actor") is True]
    violations: list[str] = []
    if len(actor_rows) != 1:
        violations.append(f"frame marks {len(actor_rows)} actor rows, expected 1")
    elif actor_rows[0].get("player_id") != decision.get("actor_id"):
        violations.append("the actor row is not the frame's actor")
    rows = 0
    visible = 0
    for player in players:
        if player.get("is_actor") is True:
            continue
        rows += 1
        if player.get("private_state_visible") is True:
            visible += 1
            continue
        seat = player.get("seat")
        public_seat = seat if type(seat) is int and 0 <= seat <= 7 else "invalid"
        for key in _PRIVATE_ROW_KEYS:
            if key in player:
                violations.append(f"seat {public_seat} exposes {key} to another principal")
        for key in sorted(str(name) for name in player):
            if key in _PRIVATE_ROW_KEYS or key in _PUBLIC_ROW_KEYS:
                continue
            shown = key if _ROW_KEY_NAME.fullmatch(key) else "invalid"
            violations.append(
                f"seat {public_seat} carries the unlisted row key {shown} for another principal"
            )
    return rows, visible, violations


def _audit_decision_frame(
    audit: FullGameHiddenInformationAudit,
    decision: dict[str, object],
    number: int,
    *,
    count: bool = True,
) -> None:
    """Audit one decision frame into ``audit``; fail closed on a leak (``number`` names it).

    With ``count`` false the frame is checked but not counted (a frame read again)."""
    rows, visible, violations = audit_actor_scoped_frame(decision)
    if violations:
        raise FullGameConformanceError(
            f"hidden information not actor-scoped at decision {number}: " + "; ".join(violations)
        )
    if not count:
        return
    audit.frames_audited += 1
    audit.non_actor_rows_audited += rows
    audit.non_actor_rows_engine_visible += visible


class FullGameConformanceResult(_StrictModel):
    schema_version: Literal["xmage-full-game-conformance-result-1.2.0"] = (
        "xmage-full-game-conformance-result-1.2.0"
    )
    scenario: FutureXmageScenario
    engine_version: str
    xmage_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    decision_protocol_version: str
    decision_count: int = Field(ge=0)
    terminal: bool
    winner_seats: tuple[int, ...]
    result_payload: dict[str, Any]
    semantic_transcript_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    raw_result_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    # Observed, never defaulted: a game-over result exists only when the bridge
    # process was shut down gracefully (acked request, exit without kill).
    shutdown_disposition: Literal["graceful_shutdown"]
    evidence_class: Literal["technical_conformance_only"] = FULL_GAME_EVIDENCE_CLASS
    consumed_gameplay_evidence: Literal[False] = False
    holdout_consumed: Literal[False] = False
    official_campaign_eligible: Literal[False] = False
    structural_decision_authority: Literal[False] = False
    tactical_decision_authority: Literal[False] = False
    xmage_rules_authority: Literal[True] = True
    commander_lab_pilot_decision_authority: Literal[True] = True
    hidden_information_actor_scoped: Literal[True] = True
    fallback_used: Literal[False] = False
    bit_exact_replay_validated: Literal[False] = False
    claim_basis: FullGameClaimBasis = Field(default_factory=FullGameClaimBasis)
    hidden_information_audit: FullGameHiddenInformationAudit = Field(
        default_factory=FullGameHiddenInformationAudit
    )


# B8 (#489): (decision_class, seat, turn_number, phase, response_digest,
# active_seat). active_seat is the turn's active player, resolved inside the
# decider's own view (active_player_id -> players[].seat).
ProgressEntry = tuple[str, int | None, int | None, str | None, str, int | None]


def _active_seat(pilot_state: Any) -> int | None:
    """The active player's seat in one actor-scoped view, or None if unresolvable."""
    if not isinstance(pilot_state, dict):
        return None
    active = pilot_state.get("active_player_id")
    seats = [
        player.get("seat")
        for player in pilot_state.get("players") or ()
        if isinstance(player, dict) and active is not None and player.get("player_id") == active
    ]
    return seats[0] if len(seats) == 1 and type(seats[0]) is int else None


class FullGameSmokeResult(_StrictModel):
    """Bounded cardinality smoke outcome (WS223).

    Proves live production startup and authoritative decision progression up
    to a calibrated decision target (or earlier terminal) with clean bounded
    shutdown. This is a lifecycle smoke, not a game-over conformance claim:
    terminal/outcome-shape evidence stays with :class:`FullGameConformanceResult`
    (live 4P gate) and the per-count unit outcome guards.
    """

    schema_version: Literal["xmage-full-game-smoke-result-1.1.0"] = (
        "xmage-full-game-smoke-result-1.1.0"
    )
    scenario_id: str
    player_count: int = Field(ge=2, le=8)
    seed: int = Field(ge=0)
    engine_version: str
    xmage_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    decision_protocol_version: str
    decision_count: int = Field(ge=1)
    smoke_decision_target: int = Field(ge=1)
    bounded_criterion_met: Literal[True]
    terminal_reached: bool
    seed_preserved: Literal[True]
    player_count_preserved: Literal[True]
    observed_decision_classes: tuple[str, ...]
    # B8 (#489): the public progress trace of the answered decisions, one
    # (decision_class, seat, turn_number, phase, response_digest) entry each.
    # Version 1.1 binds semantic selections using the existing replay fingerprints.
    # Recorded on every smoke; only --progress-turns evaluates it.
    progress_trace: tuple[ProgressEntry, ...] = ()
    stop_reason: Literal["turn_boundary", "decision_limit", "terminal"] = "decision_limit"
    stop_turn_number: int | None = None
    progress_digest: str | None = None
    unsupported_callback_seen: Literal[False] = False
    clean_shutdown: Literal[True] = True
    evidence_class: Literal["technical_conformance_only"] = FULL_GAME_EVIDENCE_CLASS
    consumed_gameplay_evidence: Literal[False] = False
    holdout_consumed: Literal[False] = False
    official_campaign_eligible: Literal[False] = False
    fallback_used: Literal[False] = False


def smoke_progress_contract(
    trace: tuple[ProgressEntry, ...],
    *,
    player_count: int,
    through_turn: int,
) -> dict[str, Any]:
    """Technical progress through a full seat cycle, with attributable responses.

    The caller separately requires the observed next-turn boundary. This trace
    requires priority in every completed turn and from every seated player; it
    never claims card behaviour or terminal full-game qualification.
    """
    turns = sorted({row[2] for row in trace if type(row[2]) is int})
    priority = [(row[1], row[2]) for row in trace if row[0] == "priority"]
    priority_turns = sorted({turn for _seat, turn in priority if type(turn) is int})
    priority_seats = sorted({seat for seat, _turn in priority if type(seat) is int})
    violations = []
    if type(player_count) is not int or not 2 <= player_count <= 8:
        violations.append("invalid player count")
    if type(through_turn) is not int or through_turn < player_count:
        violations.append("progress target must cover a full seat cycle")
    if not turns or turns[-1] < through_turn:
        violations.append(f"game did not reach turn {through_turn} (turns {turns})")
    if any(turn not in priority_turns for turn in range(1, through_turn + 1)):
        violations.append(f"priority missing from a required turn ({priority_turns})")
    if priority_seats != list(range(player_count)):
        violations.append(f"not every seat answered priority (seats {priority_seats})")
    if any(row[1] is None for row in trace):
        violations.append("a decision carried no seat")
    if any(type(row[1]) is not int or not 0 <= row[1] < player_count for row in trace):
        violations.append("a decision carried an invalid seat")
    if any(row[0] == "priority" and (type(row[2]) is not int or row[2] < 1) for row in trace):
        violations.append("a priority decision carried an invalid turn")
    if any(
        not isinstance(row[4], str) or re.fullmatch(r"[0-9a-f]{64}", row[4]) is None
        for row in trace
    ):
        violations.append("a decision carried no valid response digest")
    # Each completed turn has exactly one active player, and the completed turns
    # of a full cycle are taken by every seat: priority in every turn and from
    # every seat alone would accept one player taking turns 2..N. Priority only
    # exists inside a turn, so every priority decision must resolve the active
    # seat; pre-game choices (mulligans, commander placement) have no active
    # player yet, but any active seat they do carry must agree.
    active_by_turn: dict[int, list[int]] = {}
    unresolved_turns: set[int] = set()
    for row in trace:
        if type(row[2]) is int and 1 <= row[2] <= through_turn:
            active = row[5] if len(row) > 5 else None
            if active is None and row[0] != "priority":
                continue
            if type(active) is not int or not 0 <= active < player_count:
                unresolved_turns.add(row[2])
            elif active not in active_by_turn.setdefault(row[2], []):
                active_by_turn[row[2]].append(active)
    if unresolved_turns:
        violations.append(
            f"decisions with no valid active seat in turns {sorted(unresolved_turns)}"
        )
    active_seats_by_turn = {str(turn): seats for turn, seats in sorted(active_by_turn.items())}
    if any(len(seats) != 1 for seats in active_by_turn.values()):
        violations.append(f"a turn had more than one active seat ({active_seats_by_turn})")
    completed = {seats[0] for seats in active_by_turn.values() if len(seats) == 1}
    if type(player_count) is int and completed != set(range(player_count)):
        violations.append(
            f"the completed turns were not taken by every seat ({active_seats_by_turn})"
        )
    return {
        "schema_version": "xmage-smoke-progress-contract-1.2.0",
        "active_seats_by_turn": active_seats_by_turn,
        "through_turn": through_turn,
        "turns_observed": turns,
        "priority_turns": priority_turns,
        "priority_seats": priority_seats,
        "decisions": len(trace),
        "violations": violations,
        "met": not violations,
    }


class FullGameSemanticTapeEvidence(_StrictModel):
    """C1: replay evidence from the semantic replay tape system (WS218).

    Two tapes are recorded in fresh processes and compared step by step
    (`compare_tapes`), and the first tape is consumed by a third fresh process
    (`replay_tape`), which re-derives every legal set, selection, event digest and
    the terminal outcome from the live engine.
    """

    basis: Literal["semantic_replay_tape"] = "semantic_replay_tape"
    tape_schema_version: str
    first_tape_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    second_tape_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    recorded_steps: int = Field(ge=1)
    tape_comparison_match: bool
    compared_steps: int = Field(ge=0)
    first_divergence_kind: str | None = None
    fresh_process_replay_pass: bool
    replay_steps_verified: int = Field(ge=0)
    replay_divergence_class: str | None = None
    # The consumer's own message for the divergence. One class can come from
    # several emit sites (EARLY_TERMINATION has five), so the class alone cannot
    # say which check failed.
    replay_divergence_detail: str | None = None

    @property
    def passed(self) -> bool:
        return self.tape_comparison_match and self.fresh_process_replay_pass

    @model_validator(mode="after")
    def _divergence_consistent(self) -> FullGameSemanticTapeEvidence:
        if self.tape_comparison_match != (self.first_divergence_kind is None):
            raise ValueError("tape comparison match and first divergence disagree")
        if self.fresh_process_replay_pass != (self.replay_divergence_class is None):
            raise ValueError("fresh-process replay verdict and divergence class disagree")
        if self.replay_divergence_detail is not None and self.replay_divergence_class is None:
            raise ValueError("a replay divergence detail needs a divergence class")
        if self.fresh_process_replay_pass and self.replay_steps_verified != self.recorded_steps:
            raise ValueError("a passing replay must verify every recorded step")
        return self


class FullGameReplayGate(_StrictModel):
    schema_version: Literal["xmage-full-game-replay-gate-1.1.0"] = (
        "xmage-full-game-replay-gate-1.1.0"
    )
    scenario_id: str
    seed: int = Field(ge=0)
    # C1: decided by the semantic replay tape, never by the twin transcript hash.
    semantic_replay_match: bool
    semantic_tape: FullGameSemanticTapeEvidence
    # Diagnostic only: two same-seed runs of the conformance runner hash their
    # reduced semantic transcripts; a mismatch is reported, not the verdict.
    twin_transcript_hash_match: bool
    raw_result_match: bool
    first_semantic_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    second_semantic_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    first_raw_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    second_raw_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    bit_exact_replay_validated: Literal[False] = False
    evidence_class: Literal["technical_conformance_only"] = FULL_GAME_EVIDENCE_CLASS
    consumed_gameplay_evidence: Literal[False] = False
    holdout_consumed: Literal[False] = False

    @model_validator(mode="after")
    def _verdict_is_the_tape(self) -> FullGameReplayGate:
        if self.semantic_replay_match != self.semantic_tape.passed:
            raise ValueError("semantic_replay_match must be the semantic tape verdict")
        return self


# #739: parallel bridge JVMs run in private directories below the engine
# working directory, each with a copy of XMage's card repository.
PRIVATE_ENGINE_DIRECTORY = "private"
XMAGE_CARD_REPOSITORY_FILE = "cards.h2.mv.db"
# Beside the repository: ``size:mtime_ns`` of the database an engine imported a deck with and
# then closed cleanly, so its card scan finished.
_CARD_REPOSITORY_READY_MARKER = "cards.ready"
_H2_FILE_HEADER = b"H:2,"
_CARD_REPOSITORY_READY_MAX_BYTES = 128
_WINDOWS_LOCK_WINERRORS = frozenset({32, 33})
# Old layout: one ``private/<uuid32>`` directory per game. Orphans of it
# (a crashed Lab never removed them) are swept once they are this old.
_ORPHAN_PRIVATE_DIRECTORY = re.compile(r"[0-9a-f]{32}")
_ORPHAN_PRIVATE_DIRECTORY_AGE_SECONDS = 24 * 3600
# In a slot: the size and mtime of the shared repository the slot copied.
_SLOT_SOURCE_MARKER = "db.source"
#: ``private/seed/db``: no engine runs in it, so slots can copy it while the shared one is locked.
_SEED_DIRECTORY = "seed"
_SEED_SOURCE_MARKER = "seed.source"

# Bridge stderr kept in memory for diagnostics. Only the last 80 lines are
# ever reported (``stderr_tail``); the pump trims to this bound so a chatty
# JVM cannot grow the Lab process over a long game.
_STDERR_BUFFER_LINES = 1_000
_STDERR_TAIL_LINES = 80

# Bridge clients whose JVM is running, so an interrupted batch can stop them at
# once instead of waiting for every game in flight to finish.
_LIVE_CLIENTS: weakref.WeakSet[_RawFullGameClient] = weakref.WeakSet()
_LIVE_CLIENTS_LOCK = threading.Lock()


def kill_live_bridge_processes() -> int:
    """Kill every running full-game bridge JVM of this process; returns how many.

    Each killed client's channel is marked unusable, so its game thread fails
    fast (``BRIDGE_CLOSED``) and its ``close()`` skips the shutdown handshake.
    Used when a batch is interrupted; a killed game never becomes a record.
    """
    with _LIVE_CLIENTS_LOCK:
        clients = list(_LIVE_CLIENTS)
    killed = 0
    for client in clients:
        process = client._process
        if process is None or process.poll() is not None:
            continue
        client._transport_failure = client._transport_failure or "BRIDGE_ABORTED"
        with contextlib.suppress(OSError):
            process.kill()
            killed += 1
    return killed


# A worker slot is held with an exclusive, non-blocking lock on its lock file,
# so other threads, batches and processes skip it. Both raise OSError, with one
# of these error numbers when the slot is taken.
_LOCK_TAKEN_ERRNOS = frozenset({errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK})


def _is_lock_taken(exc: OSError) -> bool:
    return isinstance(exc, BlockingIOError) or exc.errno in _LOCK_TAKEN_ERRNOS


if sys.platform == "win32":
    import msvcrt

    def _lock_slot(descriptor: int) -> None:
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)

    def _unlock_slot(descriptor: int) -> None:
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _lock_slot(descriptor: int) -> None:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock_slot(descriptor: int) -> None:
        fcntl.flock(descriptor, fcntl.LOCK_UN)


def _copy_card_repository(source: Path, destination: Path) -> None:
    shutil.copytree(source, destination)


def _database_version(database: Path) -> str:
    status = database.stat()
    return f"{status.st_size}:{status.st_mtime_ns}"


def _h2_header_state(database: Path) -> bool | None:
    """Whether ``database`` starts like an H2 store; None while an engine locks it (Windows).

    H2 locks byte ranges: ``open`` succeeds and ``read`` raises with ``winerror`` None. A
    denial of ``open`` itself means a lock only as sharing or lock violation (32/33).
    """
    try:
        stream = database.open("rb")
    except PermissionError as exc:
        if sys.platform == "win32" and getattr(exc, "winerror", None) in _WINDOWS_LOCK_WINERRORS:
            return None
        raise
    with stream:
        try:
            return stream.read(len(_H2_FILE_HEADER)) == _H2_FILE_HEADER
        except PermissionError:
            if sys.platform == "win32":
                return None
            raise


def _is_card_database(database: Path) -> bool:
    """A readable file that starts like an H2 store; says nothing about its cards."""
    try:
        return database.is_file() and _h2_header_state(database) is True
    except OSError:
        return False


def card_repository_ready(db_dir: Path) -> bool:
    """True when ``db_dir`` holds a card repository an engine verified and nothing changed since.

    A file that merely exists may be empty, cut off or left by a killed card scan.
    """
    database = db_dir / XMAGE_CARD_REPOSITORY_FILE
    marker = db_dir / _CARD_REPOSITORY_READY_MARKER
    try:
        if not marker.is_file() or not database.is_file():
            return False
        with marker.open("rb") as stream:
            raw_marker = stream.read(_CARD_REPOSITORY_READY_MAX_BYTES + 1)
        if len(raw_marker) > _CARD_REPOSITORY_READY_MAX_BYTES:
            return False
        recorded = raw_marker.decode("utf-8")
        if recorded != _database_version(database):
            return False
    except (OSError, ValueError):
        return False
    try:
        return _h2_header_state(database) is not False  # locked by a running engine: ready
    except OSError:
        return False


def _mark_card_repository_ready(db_dir: Path) -> None:
    """Record the repository of ``db_dir`` as verified, atomically; without a database, nothing."""
    database = db_dir / XMAGE_CARD_REPOSITORY_FILE
    if not _is_card_database(database):
        return
    # written outside ``db_dir``, so a concurrent copy of the repository never sees it
    temporary = db_dir.parent / f".{_CARD_REPOSITORY_READY_MARKER}.{uuid.uuid4().hex}"
    with contextlib.suppress(OSError):
        try:
            with temporary.open("wb") as stream:
                stream.write(_database_version(database).encode("utf-8"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, db_dir / _CARD_REPOSITORY_READY_MARKER)
        finally:
            temporary.unlink(missing_ok=True)


def _shared_db_locked(db_dir: Path) -> bool:
    """True when ``db_dir`` has a card database whose header cannot be read due to an engine lock."""
    database = db_dir / XMAGE_CARD_REPOSITORY_FILE
    try:
        return database.is_file() and _h2_header_state(database) is None
    except OSError:
        return False


def _seed_version(db_dir: Path) -> str:
    """Source version label binding ``private/seed`` to the shared repository it replaces.

    An unverified repository cannot be tagged by size/mtime because an active scan changes both;
    it is bound to the configured engine pin instead so an engine update invalidates stale seeds.
    """
    if card_repository_ready(db_dir):
        try:
            return f"ready:{_database_version(db_dir / XMAGE_CARD_REPOSITORY_FILE)}"
        except OSError:
            pass
    manifest_path = Path(__file__).resolve().parents[4] / "config" / "rules_engines.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    primary = manifest.get("primary_engine") if isinstance(manifest, dict) else None
    commit = primary.get("commit") if isinstance(primary, dict) else None
    if not isinstance(commit, str) or re.fullmatch(r"[0-9a-f]{40}", commit) is None:
        raise ValueError(f"canonical XMage engine pin is missing or malformed: {commit!r}")
    return f"unverified:{commit}"


def _seed_ready(seed_root: Path, expected_version: str) -> bool:
    """True when ``seed_root/db`` is ready and ``seed.source`` matches ``expected_version``."""
    marker = seed_root / _SEED_SOURCE_MARKER
    try:
        if not marker.is_file() or not card_repository_ready(seed_root / "db"):
            return False
        with marker.open("rb") as stream:
            raw = stream.read(_CARD_REPOSITORY_READY_MAX_BYTES + 1)
        if len(raw) > _CARD_REPOSITORY_READY_MAX_BYTES:
            return False
        return raw.decode("utf-8") == expected_version
    except (OSError, ValueError):
        return False


def _try_copy_seed(seed_root: Path, expected_version: str, destination: Path) -> bool:
    """Copy a version-matched seed into ``destination``, failing soft if removed mid-copy."""
    if not _seed_ready(seed_root, expected_version):
        return False
    try:
        _copy_card_repository(seed_root / "db", destination)
        return True
    except (OSError, shutil.Error):
        shutil.rmtree(destination, ignore_errors=True)
        return False


def _remove_seed(seed_root: Path) -> None:
    with contextlib.suppress(OSError):
        (seed_root / _SEED_SOURCE_MARKER).unlink(missing_ok=True)
    shutil.rmtree(seed_root, ignore_errors=True)


def _write_seed(built_db: Path, seed_root: Path, expected_version: str) -> bool:
    """Atomically stage and swap ``built_db`` into ``seed_root`` tagged with ``expected_version``.

    Staging in a sibling directory avoids destroying an existing seed on copy failure and handles
    Windows refusing to remove an in-use directory in place. Returns True if the new seed is live.
    """
    parent = seed_root.parent
    parent.mkdir(parents=True, exist_ok=True)
    staging = parent / f".{_SEED_DIRECTORY}.{uuid.uuid4().hex}"
    backup: Path | None = None
    try:
        staging.mkdir(parents=True, exist_ok=True)
        _copy_card_repository(built_db, staging / "db")
        marker = staging / _SEED_SOURCE_MARKER
        with marker.open("wb") as stream:
            stream.write(expected_version.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        if seed_root.exists():
            with contextlib.suppress(OSError):
                (seed_root / _SEED_SOURCE_MARKER).unlink(missing_ok=True)
            backup = parent / f".{_SEED_DIRECTORY}-old.{uuid.uuid4().hex}"
            os.replace(seed_root, backup)
        os.replace(staging, seed_root)
        return True
    except (OSError, shutil.Error):
        shutil.rmtree(staging, ignore_errors=True)
        return False
    finally:
        if backup is not None:
            shutil.rmtree(backup, ignore_errors=True)


def _promote_card_repository(built: Path, shared: Path) -> None:
    """Make a verified private repository the shared one, unless the shared one is ready.

    Order: replace the database, then its marker (``os.replace`` keeps the mtime it records);
    an old marker does not match the new database. Windows refuses to replace a file that is
    open: the old repository and its marker then stay, the private one waits for a later game.
    """
    try:
        descriptor = os.open(
            shared.parent / _CARD_REPO_PROMOTION_LOCK_FILE, os.O_RDWR | os.O_CREAT, 0o600
        )
    except OSError:
        return
    try:
        _lock_slot(descriptor)
    except OSError as exc:
        with contextlib.suppress(OSError):
            os.close(descriptor)
        if _is_lock_taken(exc):
            return  # another process is promoting right now
        return
    try:
        if card_repository_ready(shared) or _shared_db_locked(shared):
            return
        with contextlib.suppress(OSError):
            shared.mkdir(exist_ok=True)
            os.replace(built / XMAGE_CARD_REPOSITORY_FILE, shared / XMAGE_CARD_REPOSITORY_FILE)
            os.replace(
                built / _CARD_REPOSITORY_READY_MARKER, shared / _CARD_REPOSITORY_READY_MARKER
            )
            shutil.rmtree(built, ignore_errors=True)
    finally:
        with contextlib.suppress(OSError):
            _unlock_slot(descriptor)
        with contextlib.suppress(OSError):
            os.close(descriptor)


def _remove_orphan_private_directories(root: Path) -> None:
    """Remove old-style ``private/<uuid32>`` directories older than 24 hours."""
    cutoff = time.time() - _ORPHAN_PRIVATE_DIRECTORY_AGE_SECONDS
    with contextlib.suppress(OSError):
        for entry in root.iterdir():
            if not _ORPHAN_PRIVATE_DIRECTORY.fullmatch(entry.name):
                continue
            with contextlib.suppress(OSError):
                if entry.is_dir() and not entry.is_symlink() and entry.stat().st_mtime < cutoff:
                    shutil.rmtree(entry, ignore_errors=True)


class _RawFullGameClient:
    """One-process client for the dedicated XMage full-game lane."""

    def __init__(
        self,
        command: tuple[str, ...],
        *,
        cwd: str | Path | None = None,
        request_timeout_seconds: float = 120.0,
        private_card_repository: bool = False,
        shutdown_grace_seconds: float = 5.0,
        copy_unverified_repository: bool = True,
        on_graceful_slot_close: Callable[[Path], None] | None = None,
    ) -> None:
        if not command:
            raise ValueError("full-game bridge command must not be empty")
        if not math.isfinite(shutdown_grace_seconds) or shutdown_grace_seconds <= 0:
            raise ValueError("shutdown_grace_seconds must be positive and finite")
        if "full-game" not in command:
            raise ValueError(
                "full-game bridge command must explicitly include the full-game subcommand"
            )
        # #816: opt-in JVM diagnostics (e.g. heap dump flags) for the bridge.
        self.command = _with_jvm_flags(command)
        self.cwd = resolve_engine_working_directory(cwd)
        self.request_timeout_seconds = request_timeout_seconds
        # How long an acked shutdown may take before the process is killed.
        # Only the CDS archive training run needs more (the JVM writes the
        # archive while it exits).
        self.shutdown_grace_seconds = shutdown_grace_seconds
        self._process: subprocess.Popen[str] | None = None
        self._stdout_queue: queue.Queue[str | None] = queue.Queue()
        self._stderr_lines: list[str] = []
        self._stdout_thread: threading.Thread | None = None
        self._stderr_thread: threading.Thread | None = None
        # Set once the request/reply pairing is lost (timeout, closed or broken
        # pipe, unparsable or unpaired reply). A late reply could still arrive
        # and be read as the answer to the next request, so the channel takes
        # no further requests, and close() skips the shutdown handshake that
        # would only wait out another full request timeout.
        self._transport_failure: str | None = None
        self.shutdown_disposition: str | None = None
        self.private_card_repository = private_card_repository
        # False for the warm-up, which must build a repository it can vouch for.
        self.copy_unverified_repository = copy_unverified_repository
        self._deck_imported = False
        self._private_directory: Path | None = None
        self._slot_lock: int | None = None
        self._on_graceful_slot_close = on_graceful_slot_close

    @property
    def stderr_tail(self) -> tuple[str, ...]:
        return tuple(self._stderr_lines[-_STDERR_TAIL_LINES:])

    @property
    def transport_failure(self) -> str | None:
        """The code that made this channel unusable, or None while it is usable."""
        return self._transport_failure

    def process_exited(self) -> bool:
        """True once a started bridge process has exited (False before start and after close)."""
        process = self._process
        return process is not None and process.poll() is not None

    def kill(self) -> None:
        """Kill a running bridge process at once (no shutdown handshake); a blocked request on
        another thread then fails and its owner closes the client."""
        process = self._process
        if process is not None:
            process.kill()

    def _transport_error(self, code: str, message: str) -> FullGameProtocolError:
        """A transport failure whose stderr stays in memory only (C4)."""
        self._transport_failure = self._transport_failure or code
        tail = self.stderr_tail
        return FullGameProtocolError(
            f"{message}: " + redacted_summary(code, tail),
            code=code,
            diagnostics=tail,
        )

    def start(self) -> None:
        if self._process is not None:
            if self._process.poll() is None:
                return
            raise FullGameProtocolError(
                f"full-game bridge already exited with code {self._process.returncode}",
                code="BRIDGE_EXITED",
            )
        self._deck_imported = False
        try:
            try:
                process_cwd = self._prepare_private_directory() or self.cwd
                self._process = subprocess.Popen(
                    self.command,
                    cwd=process_cwd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    # The bridge reads stdin and writes stdout as UTF-8 (Main.java),
                    # whatever the platform charset; the protocol stays strict.
                    encoding="utf-8",
                    errors="strict",
                    bufsize=1,
                )
                # The JVM writes stderr in its platform charset (windows-1252 on a
                # German Windows, #1815). stderr is diagnostics only: undecodable
                # bytes are kept visibly escaped instead of killing the pump.
                if isinstance(self._process.stderr, io.TextIOWrapper):
                    self._process.stderr.reconfigure(errors="backslashreplace")
            except OSError as exc:
                raise FullGameProtocolError(
                    redacted_summary("BRIDGE_START_FAILED", (str(exc),)),
                    code="BRIDGE_START_FAILED",
                    diagnostics=(str(exc),),
                ) from None
            if self._process.stdout is None or self._process.stderr is None:
                raise FullGameProtocolError(
                    "full-game bridge pipes unavailable", code="BRIDGE_START_FAILED"
                )
            self._stdout_thread = threading.Thread(
                target=self._pump_stdout,
                args=(self._process.stdout,),
                daemon=True,
            )
            self._stderr_thread = threading.Thread(
                target=self._pump_stderr,
                args=(self._process.stderr,),
                daemon=True,
            )
            self._stdout_thread.start()
            self._stderr_thread.start()
            with _LIVE_CLIENTS_LOCK:
                _LIVE_CLIENTS.add(self)
        except BaseException:
            self._abandon_start()
            raise

    def _abandon_start(self) -> None:
        """A start that failed: nothing else closes this client, so free the worker slot."""
        process = self._process
        if process is None:
            # no JVM ran, so the slot's repository is as copied and stays
            self._private_directory = None
            self._release_slot_lock()
            return
        stdout_thread = self._stdout_thread
        stderr_thread = self._stderr_thread
        self._stdout_thread = None
        self._stderr_thread = None
        self._process = None
        try:
            with contextlib.suppress(OSError):
                process.kill()
            with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                process.wait(timeout=5)
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None and not stream.closed:
                    with contextlib.suppress(OSError, ValueError):
                        stream.close()
            for thread in (stdout_thread, stderr_thread):
                join = getattr(thread, "join", None)
                if callable(join):
                    with contextlib.suppress(RuntimeError):
                        join(timeout=2)
        finally:
            self._release_private_directory(FULL_GAME_SHUTDOWN_FORCED_KILL)

    @public_full_game_errors
    def request(self, message_type: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        self.start()
        process = self._process
        if process is None:
            raise FullGameProtocolError(
                "full-game bridge did not start", code="BRIDGE_START_FAILED"
            )
        if self._transport_failure is not None:
            raise FullGameProtocolError(
                f"full-game bridge channel is unusable after {self._transport_failure}",
                code="BRIDGE_UNUSABLE",
            )
        if process.poll() is not None or process.stdin is None:
            raise self._transport_error("BRIDGE_NOT_WRITABLE", "full-game bridge is not writable")
        request_id = str(uuid.uuid4())
        body = payload or {}
        request: BridgeRequestEnvelope = {
            "protocol_version": ENGINE_PROTOCOL_VERSION,
            "request_id": request_id,
            "engine": "xmage",
            "message_type": message_type,
            "method": message_type,
            "payload": body,
            "params": body,
        }
        try:
            process.stdin.write(json.dumps(request, sort_keys=True) + "\n")
            process.stdin.flush()
        except OSError:
            # The JVM exited between poll() and write (BrokenPipeError).
            raise self._transport_error(
                "BRIDGE_NOT_WRITABLE", "full-game bridge is not writable"
            ) from None
        try:
            line = self._stdout_queue.get(timeout=self.request_timeout_seconds)
        except queue.Empty:
            raise self._transport_error(
                "BRIDGE_TIMEOUT", f"full-game bridge timeout for {message_type!r}"
            ) from None
        if line is None:
            raise self._transport_error(
                "BRIDGE_CLOSED", f"full-game bridge closed before replying to {message_type!r}"
            )
        try:
            response = EngineProtocolResponse.from_wire(json.loads(line))
        except Exception:
            self._transport_failure = "INVALID_RESPONSE"
            raise FullGameProtocolError(
                f"invalid full-game bridge response for {message_type!r}: "
                + redacted_summary("INVALID_RESPONSE", (line,)),
                code="INVALID_RESPONSE",
                diagnostics=(line,),
            ) from None
        if response.protocol_version != ENGINE_PROTOCOL_VERSION:
            raise FullGameProtocolError(
                f"protocol mismatch: expected {ENGINE_PROTOCOL_VERSION}, "
                f"received {response.protocol_version}",
                code="PROTOCOL_MISMATCH",
            )
        if response.request_id != request_id:
            self._transport_failure = "REQUEST_ID_MISMATCH"
            raise FullGameProtocolError(
                "full-game bridge response request_id mismatch", code="REQUEST_ID_MISMATCH"
            )
        if not response.success:
            error = response.errors[0] if response.errors else None
            raw = () if error is None else (error.code, error.message)
            raise FullGameProtocolError(
                f"{message_type} failed: " + redacted_summary("BRIDGE_ERROR", raw),
                code="BRIDGE_ERROR",
                diagnostics=raw,
            )
        if message_type == "import_deck":
            self._deck_imported = True
        return response.payload

    def _prepare_private_directory(self) -> str | None:
        """#739: a working directory of its own for this bridge JVM.

        XMage keeps its card repository at ``./db/cards.h2`` relative to the
        process working directory and opens it with ``AUTO_SERVER``. JVMs that
        start at the same moment in one directory collide while scanning it
        (``XMAGE_CARD_REPOSITORY_INIT_FAILED``, a null ``expansionDao``), so a
        parallel game runs in its own directory with a copy of the shared,
        already-built repository. With no shared repository yet the JVM builds
        a private one, which :meth:`_release_private_directory` may promote.

        The directory is a worker slot, ``private/slot-<n>``: the first slot
        whose ``slot-<n>.lock`` this client can lock exclusively (``flock``,
        so other threads, batches and processes skip it). The repository is
        copied into a slot once and reused by the games that follow, and
        copied again when the slot's file is missing or the shared one changed.

        A shared repository that is not ready (:func:`card_repository_ready`) never counts as
        the slot's source version. A slot with a ready repository of its own keeps it;
        otherwise the slot starts from an H2 file of the shared one, whose missing cards the
        JVM adds, or from nothing.
        """
        if not self.private_card_repository:
            return None
        shared = Path(self.cwd or ".")
        root = shared / PRIVATE_ENGINE_DIRECTORY
        root.mkdir(parents=True, exist_ok=True)
        _remove_orphan_private_directories(root)
        slot = 0
        while True:
            descriptor = os.open(root / f"slot-{slot}.lock", os.O_RDWR | os.O_CREAT, 0o600)
            try:
                _lock_slot(descriptor)
            except OSError as exc:
                os.close(descriptor)
                if not _is_lock_taken(exc):
                    raise  # no locks on this file system: no other slot would do better
                slot += 1
                continue
            break
        self._slot_lock = descriptor
        try:
            private = root / f"slot-{slot}"
            private.mkdir(exist_ok=True)
            self._private_directory = private
            source_file = shared / "db" / XMAGE_CARD_REPOSITORY_FILE
            slot_file = private / "db" / XMAGE_CARD_REPOSITORY_FILE
            marker = private / _SLOT_SOURCE_MARKER
            if card_repository_ready(shared / "db"):
                # H2 rewrites its file when a game closes it, so the slot's
                # own size says nothing; a marker records which source
                # version the slot copied.
                version = _database_version(source_file)
                current = (
                    _is_card_database(slot_file)
                    and marker.is_file()
                    and marker.read_text(encoding="utf-8") == version
                )
                if not current and _h2_header_state(source_file) is not None:
                    marker.unlink(missing_ok=True)
                    shutil.rmtree(private / "db", ignore_errors=True)
                    _copy_card_repository(shared / "db", private / "db")
                    marker.write_text(version, encoding="utf-8")
                elif not current and not card_repository_ready(private / "db"):
                    # a locked shared repository cannot be copied: drop a cut-off copy and
                    # start from the warm-up's version-matched seed, if there is one
                    marker.unlink(missing_ok=True)
                    shutil.rmtree(private / "db", ignore_errors=True)
                    seed_root = root / _SEED_DIRECTORY
                    _try_copy_seed(seed_root, f"ready:{version}", private / "db")
            # Note: a ready slot DB is kept across restarts so a Windows sharing violation
            # on os.replace promotes later without re-scanning; operators clearing subtle
            # corruption from shared/db should clear private/ as well.
            elif not card_repository_ready(private / "db"):
                marker.unlink(missing_ok=True)
                shutil.rmtree(private / "db", ignore_errors=True)
                seed_root = root / _SEED_DIRECTORY
                copied_seed = _shared_db_locked(shared / "db") and _try_copy_seed(
                    seed_root, _seed_version(shared / "db"), private / "db"
                )
                if (
                    not copied_seed
                    and self.copy_unverified_repository
                    and _is_card_database(source_file)
                ):
                    _copy_card_repository(shared / "db", private / "db")
        except BaseException:
            self._release_slot_lock()
            self._private_directory = None
            raise
        return str(private)

    def _release_slot_lock(self) -> None:
        descriptor = self._slot_lock
        self._slot_lock = None
        if descriptor is not None:
            with contextlib.suppress(OSError):
                _unlock_slot(descriptor)
            with contextlib.suppress(OSError):
                os.close(descriptor)

    def _release_private_directory(self, disposition: str) -> None:
        """Free the worker slot; promote a freshly built repository.

        The slot directory stays for the next game. Only a gracefully shut
        down JVM has closed its H2 files, so only then can a ready repository
        of the slot become the shared one, and only when the shared one is not
        ready (:func:`_promote_card_repository`). A promoted or killed JVM's
        repository leaves the slot empty or is dropped, so the next game
        starts from a clean copy.
        """
        private = self._private_directory
        if private is None:
            return
        self._private_directory = None
        shared = private.parent.parent / "db"
        built = private / "db"
        try:
            if disposition != FULL_GAME_SHUTDOWN_GRACEFUL:
                # A killed JVM may have left half-written H2 files.
                shutil.rmtree(built, ignore_errors=True)
            elif card_repository_ready(built):
                if not card_repository_ready(shared):
                    _promote_card_repository(built, shared)
                if self._on_graceful_slot_close is not None and card_repository_ready(built):
                    self._on_graceful_slot_close(built)
        finally:
            self._release_slot_lock()

    def close(self) -> str:
        """Shut the bridge process down and release a private directory."""
        disposition = self._close_process()
        if disposition == FULL_GAME_SHUTDOWN_GRACEFUL and self._deck_imported:
            directory = self._private_directory or Path(self.cwd or ".")
            _mark_card_repository_ready(directory / "db")
        self._release_private_directory(disposition)
        return disposition

    def _close_process(self) -> str:
        """Shut the bridge process down, returning the observed disposition.

        Same request/wait/kill sequence as always (no parallel lifecycle);
        the outcome is now returned instead of swallowed so evidence can
        distinguish graceful shutdown from kill/timeout/failed-shutdown:

        - ``graceful_shutdown``: shutdown request acked, process exited
          without kill;
        - ``unacked_exit``: shutdown request failed but the process exited
          on its own without kill;
        - ``forced_kill``: the process had to be killed;
        - ``already_exited``: no live process at entry (or none started).

        Never raises for teardown itself: failures are encoded in the
        returned disposition and callers fail closed where a shutdown
        claim matters.
        """
        process = self._process
        if process is None:
            return FULL_GAME_SHUTDOWN_ALREADY_EXITED
        try:
            if process.poll() is not None:
                return FULL_GAME_SHUTDOWN_ALREADY_EXITED
            shutdown_acked = self._transport_failure is None
            if shutdown_acked:
                try:
                    self.request("shutdown_engine")
                except Exception:
                    shutdown_acked = False
            if process.poll() is None:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    process.wait(timeout=self.shutdown_grace_seconds)
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
                return FULL_GAME_SHUTDOWN_FORCED_KILL
            if shutdown_acked:
                return FULL_GAME_SHUTDOWN_GRACEFUL
            return FULL_GAME_SHUTDOWN_UNACKED_EXIT
        finally:
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None and not stream.closed:
                    with contextlib.suppress(OSError):
                        stream.close()
            for thread in (self._stdout_thread, self._stderr_thread):
                if thread is not None:
                    thread.join(timeout=2)
            self._process = None
            with _LIVE_CLIENTS_LOCK:
                _LIVE_CLIENTS.discard(self)

    def _pump_stdout(self, stream: TextIO) -> None:
        try:
            for line in iter(stream.readline, ""):
                self._stdout_queue.put(line)
        finally:
            self._stdout_queue.put(None)

    def _pump_stderr(self, stream: TextIO) -> None:
        lines = self._stderr_lines
        for line in iter(stream.readline, ""):
            lines.append(line.rstrip("\n"))
            if len(lines) > _STDERR_BUFFER_LINES:
                # The pump is the only writer; readers only slice the tail.
                del lines[:-_STDERR_TAIL_LINES]

    def __enter__(self) -> _RawFullGameClient:
        self.start()
        return self

    def __exit__(self, *_args: object) -> None:
        self.shutdown_disposition = self.close()


# #818: bounded trailing window of answered decisions kept for max_decisions
# post-mortem diagnosis (tight loop vs. calibration). Compact records only.
_RECENT_DECISIONS_MAXLEN = 500
_RECENT_DECISIONS_TAIL = 8


class _RecentDecision(TypedDict):
    """Compact trailing decision record for the max_decisions post-mortem (#818).

    Only Lab-observed metadata (counts, classes, turns, seats); no prompt or
    option text, so no engine-derived strings reach the diagnostics surface.
    """

    n: int
    decision_class: str
    turn: int | None
    seat: int | None
    options: int | None


def _summarize_recent_decisions(recent: Sequence[_RecentDecision]) -> str:
    """Compact, privacy-safe post-mortem of the trailing decision window.

    Reports only counts, decision classes, turns and seats -- no prompt or
    option text, so no engine-derived strings reach the error surface (C4).
    Deterministic: ties break on class/turn/seat text.
    """
    total = len(recent)
    if total == 0:
        return "recent=none"
    class_counts: dict[str, int] = {}
    triple_counts: dict[tuple[str, str, str], int] = {}
    for record in recent:
        cls = record["decision_class"]
        class_counts[cls] = class_counts.get(cls, 0) + 1
        triple = (cls, str(record["turn"]), str(record["seat"]))
        triple_counts[triple] = triple_counts.get(triple, 0) + 1
    classes = ",".join(
        f"{cls}={count}"
        for cls, count in sorted(class_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    )
    top = sorted(triple_counts.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1], kv[0][2]))[:5]
    top_str = ",".join(f"{cls}@turn={turn}/seat={seat}:{count}" for (cls, turn, seat), count in top)
    tail = ",".join(
        f"{record['n']}:{record['decision_class']}"
        f"@turn={record['turn']}/seat={record['seat']}"
        f"/opts={record['options']}"
        for record in list(recent)[-_RECENT_DECISIONS_TAIL:]
    )
    return f"recent=total:{total} classes={{{classes}}} top=[{top_str}] tail=[{tail}]"


def _with_jvm_flags(command: tuple[str, ...]) -> tuple[str, ...]:
    """Splice COMMANDER_LAB_XMAGE_JVM_FLAGS into a java launcher command.

    Opt-in diagnostics for the bridge JVM (e.g. -XX:+HeapDumpOnOutOfMemoryError
    -XX:HeapDumpPath=... for #816). Only applies when the command actually
    launches java; any other launcher is left untouched.
    """
    raw = os.getenv(XMAGE_JVM_FLAGS_ENV)
    if not raw or not raw.strip():
        return command
    extra = tuple(shlex.split(raw))
    if not extra or not command:
        return command
    launcher = os.path.basename(command[0]).lower()
    if launcher not in ("java", "javaw", "java.exe"):
        return command
    return (command[0], *extra, *command[1:])


# A bridge JVM that starts while another one has just touched the card repository can fail deck
# import before any game exists (H2 "Lock file recently modified", #731, #878). Same codes and
# back-off as the batch runner's start-up retry in full_game_batch.
_STARTUP_COLLISION_CODES = frozenset({"XMAGE_CARD_REPOSITORY_INIT_FAILED"})
FULL_GAME_STARTUP_ATTEMPTS = 4
FULL_GAME_STARTUP_BACKOFF_SECONDS = 3.0

# A chunk's first game on a cold JVM can hit BRIDGE_TIMEOUT during pre-game
# initialization (H2 repository scan, class loading, JIT) before any decision
# is taken (Refs #2100). Retry once strictly before _drive() starts; mid-game
# hangs are never retried.
COLD_START_RETRY_ATTEMPTS = 2
COLD_START_RETRY_BACKOFF_SECONDS = 2.0
CARD_REPOSITORY_WARMUP_TIMEOUT_SECONDS = 300.0
_CARD_REPO_WARMUP_LOCK_FILE = "card_repository_warmup.lock"
_CARD_REPO_PROMOTION_LOCK_FILE = "card_repository_promotion.lock"


def is_startup_collision(exc: Exception) -> bool:
    """True when ``exc`` is the card repository start-up collision: nothing of the game exists
    yet, so it may be started again in a fresh bridge process."""
    if not isinstance(exc, FullGameProtocolError):
        return False
    return any(str(item) in _STARTUP_COLLISION_CODES for item in (exc.diagnostics or ()))


def is_cold_start_timeout(exc: Exception) -> bool:
    """True when ``exc`` is a ``BRIDGE_TIMEOUT`` raised before the game began."""
    return isinstance(exc, FullGameProtocolError) and exc.code == "BRIDGE_TIMEOUT"


def ensure_shared_card_repository(
    command: Sequence[str],
    *,
    deck: RulesDeckInput,
    cwd: str | Path | None = None,
    timeout_seconds: float = CARD_REPOSITORY_WARMUP_TIMEOUT_SECONDS,
) -> bool:
    """Initialize XMage's shared H2 card repository once before parallel workers start (Refs #2100).

    When ``workers > 1`` chunks start on a cold runtime directory without a ready repository
    (:func:`card_repository_ready`), each worker otherwise builds its own 260 MB H2 database concurrently and hits the 120 s
    request timeout on its chunk-start game. Running one serialized ``start_engine`` +
    ``import_deck`` pass in an isolated private slot first lets ``_RawFullGameClient`` promote
    ``private/slot-N/db`` to ``shared/db`` only after an answered import and a graceful shutdown
    (discarding any half-written DB on timeout or crash), so every subsequent worker slot copies
    the completed repository in milliseconds. An old repository that was never verified stays
    until the new one replaces it. A repository that a running engine locks (ready or unverified)
    cannot be copied: the pass then builds in a slot and keeps a version-tagged copy under
    ``private/seed/``; once the shared repository is ready and unlocked, that seed is removed.

    Returns ``True`` when this call left a ready repository or version-matched seed, ``False``
    when one already existed (or the new one could not be put in place yet).
    """
    shared = Path(resolve_engine_working_directory(cwd) or ".")
    repository = shared / "db"
    seed_root = shared / PRIVATE_ENGINE_DIRECTORY / _SEED_DIRECTORY

    def nothing_to_warm() -> bool:
        if _shared_db_locked(repository):
            return _seed_ready(seed_root, _seed_version(repository))
        return card_repository_ready(repository)

    if nothing_to_warm() and (_shared_db_locked(repository) or not seed_root.exists()):
        return False
    shared.mkdir(parents=True, exist_ok=True)
    lock_path = shared / _CARD_REPO_WARMUP_LOCK_FILE
    descriptor = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    locked = False
    try:
        deadline = time.monotonic() + max(1.0, float(timeout_seconds))
        while True:
            try:
                _lock_slot(descriptor)
                locked = True
                break
            except OSError as exc:
                if not _is_lock_taken(exc):
                    raise
                if nothing_to_warm():
                    return False
                if time.monotonic() >= deadline:
                    raise FullGameProtocolError(
                        "timed out waiting for shared card repository warm-up lock",
                        code="BRIDGE_TIMEOUT",
                    ) from None
                time.sleep(0.25)
        if nothing_to_warm():
            if card_repository_ready(repository) and not _shared_db_locked(repository):
                _remove_seed(seed_root)
            return False
        payload = XmageFullGameRunner._deck_payload(deck)
        wrote_seed = [False]

        def _capture_seed(built_db: Path) -> None:
            if _shared_db_locked(repository):
                wrote_seed[0] = _write_seed(built_db, seed_root, _seed_version(repository))

        client = _RawFullGameClient(
            tuple(command),
            cwd=shared,
            request_timeout_seconds=timeout_seconds,
            private_card_repository=True,
            copy_unverified_repository=False,
            on_graceful_slot_close=_capture_seed,
        )
        with client:
            started = cast(StartEngineWire, client.request("start_engine"))
            if started.get("lane") != FULL_GAME_LANE:
                raise FullGameConformanceError("bridge did not enter explicit full-game lane")
            client.request("import_deck", {"deck": payload})
        if card_repository_ready(repository) and not _shared_db_locked(repository):
            _remove_seed(seed_root)
            return True
        return wrote_seed[0]
    finally:
        if locked:
            with contextlib.suppress(OSError):
                _unlock_slot(descriptor)
        with contextlib.suppress(OSError):
            os.close(descriptor)


def public_error(exc: Exception) -> Exception:
    """The exception a public :class:`XmageFullGameRunner` method would raise for ``exc``."""

    @public_full_game_errors
    def reraise() -> None:
        raise exc

    try:
        reraise()
    except Exception as public:
        return public
    raise AssertionError("unreachable")


DECK_GATE_HASH_MISMATCH = "deck_hash_mismatch"
DECK_GATE_DUPLICATE_CARD = "deck_duplicate_card"
DECK_GATE_COLOR_IDENTITY_VIOLATION = "deck_color_identity_violation"
DECK_GATE_COLOR_IDENTITY_UNKNOWN = "deck_color_identity_unknown"

# Legacy stored hash for the real kaervek/current deck (#1039, review follow-up):
# data/decks/opponents/kaervek/current/deck.json stores deck_hash
# LEGACY_KAERVEK_DECK_HASH, computed from the snapshot format rather than from
# RulesDeckInput fields, so none of the formulas above reproduce it. For the
# same transformed deck, the gate's rules_hash is LEGACY_KAERVEK_RULES_HASH.
# Accepting this one pair is therefore not a general bypass: it pins exactly
# one deck_id to exactly one deck content (any changed content yields a
# different rules_hash and does not get the legacy hash added). Without the
# pair, the unchanged real-4p smoke deck would fail the gate.
LEGACY_KAERVEK_DECK_ID = "kaervek/current"
LEGACY_KAERVEK_RULES_HASH = "6d9b9f72fa9658f21e7f9b49a3e7cdbce6e89a2dac357b16b3147f385d4063ce"
LEGACY_KAERVEK_DECK_HASH = "aa7a90a4e5cf32f40b1c9832d329aa03f6f7bf130f2d2e9c1e80d10e97c53c7a"


def _valid_deck_hashes(deck: RulesDeckInput) -> set[str]:
    grouped: dict[tuple[str, str], int] = {}
    for name in deck.commander_names:
        key = (oracle_lookup_key(name), "commander")
        grouped[key] = grouped.get(key, 0) + 1
    for name in deck.mainboard:
        key = (oracle_lookup_key(name), "main")
        grouped[key] = grouped.get(key, 0) + 1
    rules_hash = sha256_value(
        {
            "format": "commander",
            "commanders": sorted(oracle_lookup_key(name) for name in deck.commander_names),
            "uses_partner": len(deck.commander_names) > 1,
            "cards": [
                {"name": name, "zone": zone, "quantity": quantity}
                for (name, zone), quantity in sorted(grouped.items())
            ],
        }
    )
    played_hash = sha256_value(
        {"commander_names": sorted(deck.commander_names), "mainboard": sorted(deck.mainboard)}
    )
    valid_hashes: set[str] = {rules_hash, played_hash}
    for candidate_id in {deck.deck_id, deck.deck_id.split("#", 1)[0]}:
        for candidate_main in (
            list(deck.mainboard),
            sorted(deck.mainboard),
            sorted(deck.mainboard, key=lambda c: (c.casefold(), c)),
        ):
            valid_hashes.add(
                sha256_value(
                    {
                        "deck_id": candidate_id,
                        "commander_names": list(deck.commander_names),
                        "mainboard": candidate_main,
                        "sideboard": list(deck.sideboard),
                    }
                )
            )
            valid_hashes.add(
                deck_content_digest(
                    deck_id=candidate_id,
                    commander_names=deck.commander_names,
                    mainboard=tuple(candidate_main),
                )
            )
    if deck.deck_id == LEGACY_KAERVEK_DECK_ID and rules_hash == LEGACY_KAERVEK_RULES_HASH:
        valid_hashes.add(LEGACY_KAERVEK_DECK_HASH)
    return valid_hashes


def _is_multi_copy_allowed(card_name: str) -> bool:
    if is_basic_land_name(card_name):
        return True
    facts = card_facts(card_name)
    if facts is not None:
        if "basic" in facts.types and "land" in facts.types:
            return True
        text = facts.oracle_text.casefold()
        if "a deck can have any number of cards named" in text or "a deck can have up to " in text:
            return True
    return False


def _card_color_identity(name: str) -> frozenset[str] | None:
    facts = card_facts(name)
    if facts is not None:
        return facts.color_identity
    if oracle_lookup_key(name) == oracle_lookup_key("Isamaru, Hound of Konda"):
        return frozenset({"W"})
    return None


def _validate_deck_construction(deck: RulesDeckInput) -> None:
    """Validate static deck construction and data integrity before bridge import.

    Abgrenzung zu AGENTS.md §2 (Rules Authority): Dieses Gate prüft ausschließlich
    die statische Deck-Konstruktion und Daten-Integrität vor dem Bridge-Import
    (import_deck), NICHT Spiel-Legalität im laufenden Spiel (XMage bleibt die einzige
    Rules Engine für Legalität, Kosten, Mana, Stack, Priority, Targets, Combat, Trigger,
    Layers/SBA, Zonen, Commander-/Multiplayer-Regeln und RNG).

    Pass-3-Befund B-04 Doku (XmageDeckImporter.java vs. XMage Commander-Validator):
    XmageDeckImporter.java prüft deck_hash nur auf non-blank, prüft
    Commander-/Mainboard-/Sideboard-Kardinalitäten (100 Karten gesamt, 1..2 Commander,
    0 Sideboard) und Kartenauflösung im CardRepository, führt beim Import aber weder eine
    Inhalts-Hash-Prüfung noch den mage.deck.Commander-Deckvalidator (Singleton-Regel
    CR 903.5b, Farbidentität CR 903.4 / CR 903.5c, Banned-Liste) aus. Deshalb schließt
    dieses Lab-seitige Pre-Import-Gate die Lücke vor import_deck fail-closed mit eigenen
    Fehlercodes (deck_hash_mismatch, deck_duplicate_card, deck_color_identity_violation).
    """
    if deck.deck_hash is None:
        raise FullGameConformanceError(f"deck_hash required for {deck.deck_id}")
    if deck.deck_hash not in _valid_deck_hashes(deck):
        raise FullGameConformanceError(
            f"{DECK_GATE_HASH_MISMATCH}: deck {deck.deck_id} hash {deck.deck_hash} "
            "does not match deck content"
        )

    first_name_by_key: dict[str, str] = {}
    counts: Counter[str] = Counter()
    for name in (*deck.commander_names, *deck.mainboard):
        key = oracle_lookup_key(name)
        if key not in first_name_by_key:
            first_name_by_key[key] = name
        counts[key] += 1

    for key, count in counts.items():
        if count > 1:
            orig_name = first_name_by_key[key]
            if not _is_multi_copy_allowed(orig_name):
                raise FullGameConformanceError(
                    f"{DECK_GATE_DUPLICATE_CARD}: deck {deck.deck_id} contains "
                    f"{count} copies of non-basic card {orig_name!r}"
                )

    unknown = sorted(
        {
            name
            for name in (*deck.commander_names, *deck.mainboard)
            if _card_color_identity(name) is None
        }
    )
    if unknown:
        # A card the catalog does not know cannot be checked: refuse instead of skipping it.
        shown = ", ".join(repr(name) for name in unknown[:5])
        raise FullGameConformanceError(
            f"{DECK_GATE_COLOR_IDENTITY_UNKNOWN}: deck {deck.deck_id} has {len(unknown)} "
            f"card(s) without a known color identity, e.g. {shown}"
        )
    commander_ci: frozenset[str] = frozenset().union(
        *(ci for ci in map(_card_color_identity, deck.commander_names) if ci is not None)
    )
    for card_name in deck.mainboard:
        card_ci = _card_color_identity(card_name)
        if card_ci is not None and not card_ci.issubset(commander_ci):
            raise FullGameConformanceError(
                f"{DECK_GATE_COLOR_IDENTITY_VIOLATION}: card {card_name!r} color "
                f"identity {sorted(card_ci)} is outside commander color "
                f"identity {sorted(commander_ci)} in deck {deck.deck_id}"
            )


#: The public name of the bridge client type (annotations of runner hooks outside this module).
FullGameBridgeClient = _RawFullGameClient
#: The runner's deck construction gate, public for a check without a game (Studio draft check).
validate_deck_construction = _validate_deck_construction


def _note_free_mulligans(policy: object, free_mulligans: int | None) -> None:
    """Tell the pilots behind ``policy`` (wrappers included) the table's mulligan override."""
    while policy is not None and not isinstance(policy, ExternalPilotDecisionPolicy):
        policy = getattr(policy, "_inner", None)
    if policy is not None:
        policy.free_mulligans = free_mulligans


TACTICAL_PROBE_PROPERTY = "commanderlab.fullGame.tacticalProbe"
TACTICAL_PROBE_FLAG = f"-D{TACTICAL_PROBE_PROPERTY}=true"


def tactical_probe_setting(command: Sequence[str] | None) -> bool | None:
    """What a bridge command says about the look-ahead, read as the JVM reads it; None: nothing.

    Only options before ``-jar`` reach the JVM, and the last one of a name counts.
    """
    words = tuple(command or ())
    options = words[: words.index("-jar")] if "-jar" in words else words
    name = f"-D{TACTICAL_PROBE_PROPERTY}"
    said = [word for word in options if word == name or word.startswith(f"{name}=")]
    return said[-1].partition("=")[2].lower() == "true" if said else None


class BridgeCombatProbe:
    """The look-ahead messages of one bridge process; a refusal is not a failed game."""

    def __init__(self, client: FullGameBridgeClient) -> None:
        self._client = client

    def start(
        self, decision_id: str, declaration: Mapping[str, Sequence[str]] | None
    ) -> dict[str, object]:
        wire = None if declaration is None else {k: list(v) for k, v in declaration.items()}
        return self._request(
            "start_tactical_probe", {"decision_id": decision_id, "declaration": wire}
        )

    def step(self, probe_id: str, response: dict[str, object]) -> dict[str, object]:
        return self._request("step_tactical_probe", {"probe_id": probe_id, "response": response})

    def require_support(self) -> None:
        """Stop a game that would be named a look-ahead game on a bridge without look-ahead."""
        with suppress(ProbeRefused):  # no probe is open, so a bridge that has them refuses
            self.step("", {})

    def _request(self, message_type: str, payload: dict[str, object]) -> dict[str, object]:
        try:
            reply = self._client.request(message_type, payload)
        except FullGameProtocolError as exc:
            if exc.code != "BRIDGE_ERROR":  # the bridge itself is gone or talks nonsense
                raise
            if "unsupported_message" in exc.diagnostics:
                raise FullGameConformanceError(
                    "this bridge has no combat look-ahead: the engine file is older than the pilots"
                ) from None
            raise ProbeRefused(str(exc)) from None
        decision = reply.get("decision")
        if isinstance(decision, dict) and audit_actor_scoped_frame(decision)[2]:
            raise FullGameConformanceError("a look-ahead frame carries hidden information")
        return reply


def attach_look_ahead(policy: object, probe: BridgeCombatProbe) -> None:
    """Give the pilots behind ``policy`` (wrappers included) the look-ahead of this bridge."""
    while policy is not None and not hasattr(policy, "look_ahead"):
        policy = getattr(policy, "_inner", None)
    if policy is None:
        raise FullGameConformanceError("this policy cannot use the combat look-ahead")
    probe.require_support()
    policy.look_ahead(probe)


class FullGameDecisionPolicy(Protocol):
    """Structural contract of a full-game decision policy (pilots or a recording wrapper)."""

    def decide(self, decision: dict[str, object]) -> dict[str, object]: ...


class XmageFullGameRunner:
    """Run one isolated 2..8-player XMage Commander game with Commander Lab pilot policy."""

    MIN_PLAYERS = 2
    # Seven and eight seats since #1672 (Owner instruction 2026-11-22, SIMULATE only); the Studio
    # seat locks (``studio.launch``) decide what is released, this is what the runner can seat.
    MAX_PLAYERS = 8
    # A bridge built before #1672 announces 6; it still runs tables of 2 to 6 seats, and a
    # table above its maximum is refused by the range check of the handshake (fail-closed).
    ACCEPTED_LANE_MAX_PLAYERS = (6, 8)
    DECK_GATE_HASH_MISMATCH = DECK_GATE_HASH_MISMATCH
    DECK_GATE_DUPLICATE_CARD = DECK_GATE_DUPLICATE_CARD
    DECK_GATE_COLOR_IDENTITY_VIOLATION = DECK_GATE_COLOR_IDENTITY_VIOLATION
    DECK_GATE_COLOR_IDENTITY_UNKNOWN = DECK_GATE_COLOR_IDENTITY_UNKNOWN
    _validate_deck_construction = staticmethod(_validate_deck_construction)
    _valid_deck_hashes = staticmethod(_valid_deck_hashes)
    _is_multi_copy_allowed = staticmethod(_is_multi_copy_allowed)
    _card_color_identity = staticmethod(_card_color_identity)

    def __init__(
        self,
        command: tuple[str, ...] | None = None,
        *,
        cwd: str | Path | None = None,
        request_timeout_seconds: float = 120.0,
        max_decisions: int = 50_000,
        private_card_repository: bool = False,
        shutdown_grace_seconds: float = 5.0,
    ) -> None:
        # #1037 startup gate: a corrupt or under-covering pilot card catalog stops the run
        # here (CardCatalogError) instead of silently degrading pilot decisions.
        assert_catalog_ready()
        self.command = command or self.command_from_environment()
        self.cwd = cwd
        # #739: run each bridge JVM with its own copy of the card repository
        # (set by the batch runner for parallel games).
        self.private_card_repository = private_card_repository
        self.request_timeout_seconds = request_timeout_seconds
        self.shutdown_grace_seconds = shutdown_grace_seconds
        self.max_decisions = max_decisions
        if self.max_decisions < 1:
            raise ValueError("max_decisions must be positive")
        # Armed by run() for the duration of one game (C2 per-frame audit).
        self._hidden_audit: FullGameHiddenInformationAudit | None = None

    @property
    def combat_look_ahead(self) -> bool:
        """Whether the pilots try combat declarations on copies of the game (#2680): on when
        the bridge command switches the bridge's side of it on."""
        return tactical_probe_setting(self.command) is True

    @staticmethod
    def command_from_environment() -> tuple[str, ...] | None:
        raw = os.getenv(XMAGE_FULL_GAME_COMMAND_ENV)
        return parse_command_text(raw) if raw else None

    @public_full_game_errors
    def run(
        self,
        *,
        scenario: FutureXmageScenario,
        decks: tuple[RulesDeckInput, ...],
        pilots: tuple[FullGamePilotBinding, ...],
        free_mulligans: int | None = None,
        range_of_influence: str | None = None,
    ) -> FullGameConformanceResult:
        command = self.command
        if command is None:
            raise FullGameConformanceError(
                f"full-game bridge is not configured; set {XMAGE_FULL_GAME_COMMAND_ENV}"
            )
        norm_free, norm_roi = normalize_table_options(free_mulligans, range_of_influence)
        policy = self.decision_policy(scenario, decks, pilots)
        _note_free_mulligans(policy, norm_free)
        audit = FullGameHiddenInformationAudit()
        self._hidden_audit = audit

        with _RawFullGameClient(
            command,
            cwd=self.cwd,
            request_timeout_seconds=self.request_timeout_seconds,
            private_card_repository=self.private_card_repository,
            shutdown_grace_seconds=self.shutdown_grace_seconds,
        ) as client:
            if norm_free is not None or norm_roi is not None:
                provider = self._open_game(
                    client,
                    scenario,
                    decks,
                    free_mulligans=norm_free,
                    range_of_influence=norm_roi,
                )
            else:
                provider = self._open_game(client, scenario, decks)
            try:
                _decision_count, _, terminal = self._drive(client, policy, stop_after=None)
            finally:
                self._hidden_audit = None
            if terminal is not True:
                raise FullGameConformanceError("full game ended without a terminal state")
            result = cast(FullGameResultWire, client.request("get_full_game_result"))
        # The same lifecycle gate as the bounded smoke: a game-over result rests
        # on an observed graceful shutdown, never on a suppressed kill/timeout.
        disposition = getattr(client, "shutdown_disposition", None)
        if disposition != FULL_GAME_SHUTDOWN_GRACEFUL:
            raise FullGameConformanceError(f"full game shutdown not graceful: {disposition}")
        return self._build_result(
            scenario, provider, result, shutdown_disposition=disposition, hidden_audit=audit
        )

    def run_batch(
        self,
        games: Sequence[
            tuple[
                FutureXmageScenario,
                tuple[RulesDeckInput, ...],
                tuple[FullGamePilotBinding, ...],
            ]
        ],
    ) -> list[FullGameConformanceResult | Exception]:
        """Play several games in one bridge process (Owner decision 2026-10-15).

        Opt-in for batch measurement runs only; evidence lanes keep :meth:`run`, one
        game per process. The bridge must be started with
        ``-Dcommanderlab.fullGame.gamesPerJvm=N`` for at least ``len(games)``. Each game
        is shut down before the next one starts. After a failed game the process is
        discarded and the remaining games start in a fresh one. Every result rests on
        the graceful shutdown of the process that played it.

        A game that finished before such a failure cannot rest on that shutdown when the
        failure was a hang or a lost transport: the process is killed, not shut down. The
        game itself is fine and games are deterministic, so it is played again alone in its
        own process; its result then rests on that process's graceful shutdown. A neighbour's
        hang costs the finished games a replay, not their result.

        A first game that fails on the card repository start-up collision says nothing about
        the game; it is started again in a fresh process (up to ``FULL_GAME_STARTUP_ATTEMPTS`` times,
        with back-off), as the batch runner does for single games. Likewise, a first game in
        a fresh process that hits ``BRIDGE_TIMEOUT`` before ``_drive`` begins (JVM / H2 cold
        start) is retried once in a fresh process (up to ``COLD_START_RETRY_ATTEMPTS`` total
        attempts); mid-game hangs and timeouts on later games in a warm process never retry.
        """
        return self._run_batch(games, replay_after_unclean_exit=True)

    def _run_batch(
        self,
        games: Sequence[
            tuple[
                FutureXmageScenario,
                tuple[RulesDeckInput, ...],
                tuple[FullGamePilotBinding, ...],
            ]
        ],
        *,
        replay_after_unclean_exit: bool,
    ) -> list[FullGameConformanceResult | Exception]:
        command = self.command
        if command is None:
            raise FullGameConformanceError(
                f"full-game bridge is not configured; set {XMAGE_FULL_GAME_COMMAND_ENV}"
            )
        outcomes: list[FullGameConformanceResult | Exception] = []
        pending = list(games)
        startup_attempts: dict[int, int] = {}
        cold_start_attempts: dict[int, int] = {}
        while pending:
            played: list[tuple[int, Any, ProviderIdentityWire, FullGameResultWire, Any]] = []
            game_failed = False
            backoff = 0.0
            client = _RawFullGameClient(
                command,
                cwd=self.cwd,
                request_timeout_seconds=self.request_timeout_seconds,
                private_card_repository=self.private_card_repository,
                shutdown_grace_seconds=self.shutdown_grace_seconds,
            )
            with client:
                while pending:
                    scenario, decks, pilots = pending.pop(0)
                    index = len(outcomes)
                    outcomes.append(FullGameConformanceError("game not finished"))
                    opened = False
                    try:
                        policy = self.decision_policy(scenario, decks, pilots)
                        audit = FullGameHiddenInformationAudit()
                        self._hidden_audit = audit
                        try:
                            provider = self._open_game(client, scenario, decks)
                            opened = True
                            _count, _, terminal = self._drive(client, policy, stop_after=None)
                        finally:
                            self._hidden_audit = None
                        if terminal is not True:
                            raise FullGameConformanceError("full game ended without game over")
                        result = cast(FullGameResultWire, client.request("get_full_game_result"))
                        client.request("shutdown_game")
                    except Exception as exc:  # the process is suspect; start a fresh one
                        attempts = startup_attempts.get(index, 0) + 1
                        if (
                            not played
                            and is_startup_collision(exc)
                            and attempts < FULL_GAME_STARTUP_ATTEMPTS
                        ):
                            # nothing of this game exists yet: start it again, not as a failure
                            startup_attempts[index] = attempts
                            backoff = FULL_GAME_STARTUP_BACKOFF_SECONDS * attempts
                            outcomes.pop()
                            pending.insert(0, games[index])
                            break
                        cold_attempts = cold_start_attempts.get(index, 0) + 1
                        if (
                            not played
                            and not opened
                            and is_cold_start_timeout(exc)
                            and cold_attempts < COLD_START_RETRY_ATTEMPTS
                        ):
                            # cold JVM timed out during pre-game init (0 decisions): retry once
                            cold_start_attempts[index] = cold_attempts
                            backoff = COLD_START_RETRY_BACKOFF_SECONDS * cold_attempts
                            outcomes.pop()
                            pending.insert(0, games[index])
                            break
                        outcomes[index] = public_error(exc)
                        game_failed = True
                        break
                    played.append((index, scenario, provider, result, audit))
            if backoff:
                time.sleep(backoff)  # the failed process has released its card repository slot
            disposition = getattr(client, "shutdown_disposition", None)
            for index, scenario, provider, result, audit in played:
                if (
                    replay_after_unclean_exit
                    and game_failed
                    and disposition != FULL_GAME_SHUTDOWN_GRACEFUL
                ):
                    outcomes[index] = self._run_batch(
                        [games[index]], replay_after_unclean_exit=False
                    )[0]
                    continue
                try:
                    outcomes[index] = self._build_result(
                        scenario,
                        provider,
                        result,
                        shutdown_disposition=disposition,
                        hidden_audit=audit,
                    )
                except Exception as exc:
                    outcomes[index] = public_error(exc)
        return outcomes

    @public_full_game_errors
    def run_smoke(
        self,
        *,
        scenario: FutureXmageScenario,
        decks: tuple[RulesDeckInput, ...],
        pilots: tuple[FullGamePilotBinding, ...],
        smoke_decision_target: int = 25,
        stop_at_turn: int | None = None,
    ) -> FullGameSmokeResult:
        """Drive a bounded live lifecycle smoke for one supported cardinality.

        Reuses the exact fail-closed validation, handshake, seed/count binding,
        and authoritative pilot policy of :meth:`run`, but stops after
        ``smoke_decision_target`` answered decisions (or earlier terminal) and
        shuts the engine down cleanly instead of requiring game over. Any
        unsupported engine callback surfaces as ``FullGameProtocolError`` /
        ``FullGameConformanceError`` from the shared drive loop, failing the
        smoke closed.
        """
        if smoke_decision_target < 1:
            raise ValueError("smoke_decision_target must be positive")
        command = self.command
        if command is None:
            raise FullGameConformanceError(
                f"full-game bridge is not configured; set {XMAGE_FULL_GAME_COMMAND_ENV}"
            )
        policy = self.decision_policy(scenario, decks, pilots)

        client = _RawFullGameClient(
            command,
            cwd=self.cwd,
            request_timeout_seconds=self.request_timeout_seconds,
            private_card_repository=self.private_card_repository,
            shutdown_grace_seconds=self.shutdown_grace_seconds,
        )
        with client:
            provider = self._open_game(client, scenario, decks)
            progress: list[ProgressEntry] = []
            stop: dict[str, Any] = {}
            decision_count, observed, terminal = self._drive(
                client,
                policy,
                stop_after=smoke_decision_target,
                stop_at_turn=stop_at_turn,
                progress=progress,
                stop=stop,
            )
        # P1 shutdown evidence: a bounded smoke PASS must rest on observed
        # graceful shutdown, never on a suppressed kill/timeout. Anything
        # else fails the smoke closed (message carries the disposition).
        disposition = getattr(client, "shutdown_disposition", None)
        if disposition != FULL_GAME_SHUTDOWN_GRACEFUL:
            raise FullGameConformanceError(
                "bounded smoke shutdown not graceful: "
                f"{disposition} (decisions={decision_count} terminal={terminal})"
            )
        if decision_count == 0:
            raise FullGameConformanceError(
                "bounded smoke observed no authoritative decisions before terminal"
            )

        if stop_at_turn is not None and stop.get("reason") != "turn_boundary":
            raise FullGameConformanceError(
                f"bounded smoke stopped before required turn boundary: {stop.get('reason')}"
            )

        return FullGameSmokeResult(
            scenario_id=scenario.scenario_id,
            player_count=scenario.player_count,
            seed=scenario.seed,
            engine_version=str(provider.get("engine_version", "unknown")),
            xmage_commit=scenario.xmage_commit,
            decision_protocol_version=FULL_GAME_DECISION_PROTOCOL_VERSION,
            decision_count=decision_count,
            smoke_decision_target=smoke_decision_target,
            bounded_criterion_met=True,
            terminal_reached=terminal,
            seed_preserved=True,
            player_count_preserved=True,
            observed_decision_classes=tuple(observed),
            stop_reason=stop.get("reason", "terminal" if terminal else "decision_limit"),
            stop_turn_number=stop.get("turn"),
            progress_trace=tuple(progress),
            progress_digest=hashlib.sha256(
                json.dumps(progress, separators=(",", ":")).encode("utf-8")
            ).hexdigest(),
        )

    # --- public step sequence (D-3, #1663) ---------------------------------------------------
    # One protocol driver: every step below delegates to the same private hook that run(),
    # run_batch() and run_smoke() use, so a subclass that overrides a hook (recording, frame
    # digest) changes both paths alike. Callers outside this module use only these names.

    def decision_policy(
        self,
        scenario: FutureXmageScenario,
        decks: tuple[RulesDeckInput, ...],
        pilots: tuple[FullGamePilotBinding, ...],
    ) -> FullGameDecisionPolicy:
        """Validate one game's inputs and return the pilots' policy for it (no engine yet)."""
        return self._validated_policy(scenario, decks, pilots)

    def after_drive(self, client: FullGameBridgeClient, *, terminal: bool) -> None:
        """Public hook called once when ``_drive`` returns normally (before result/shutdown)."""

    def open_session(
        self, *, client_factory: Callable[..., FullGameBridgeClient] | None = None
    ) -> FullGameBridgeSession:
        """A bridge process for one or more games, not started yet (``start`` or ``with``).

        ``client_factory`` builds the client in place of the module's own (same arguments);
        with a factory the runner needs no command of its own (a test double)."""
        return FullGameBridgeSession(self, client_factory=client_factory)

    @staticmethod
    def deck_payload(deck: RulesDeckInput) -> FullGameDeckPayload:
        """The ``import_deck`` payload of ``deck``, after the deck construction gate."""
        return XmageFullGameRunner._deck_payload(deck)

    @classmethod
    def conformance_result(
        cls,
        scenario: FutureXmageScenario,
        provider: ProviderIdentityWire,
        result: FullGameResultWire,
        *,
        shutdown_disposition: str | None = None,
        hidden_audit: FullGameHiddenInformationAudit | None = None,
    ) -> FullGameConformanceResult:
        """The checked result of a finished game (same checks as :meth:`run`)."""
        return cls._build_result(
            scenario,
            provider,
            result,
            shutdown_disposition=shutdown_disposition,
            hidden_audit=hidden_audit,
        )

    @staticmethod
    def result_sha256(value: SemanticTranscript | FullGameResultWire) -> str:
        """The canonical SHA-256 of a semantic transcript or raw result (transcript hash)."""
        return XmageFullGameRunner._sha256(value)

    def _validated_policy(
        self,
        scenario: FutureXmageScenario,
        decks: tuple[RulesDeckInput, ...],
        pilots: tuple[FullGamePilotBinding, ...],
    ) -> ExternalPilotDecisionPolicy:
        self._validate_inputs(scenario, decks, pilots)
        runtime_pilots = tuple(
            _RuntimePilot(
                binding=binding,
                pilot=build_pilot(binding.config, strategy=binding.strategy),
            )
            for binding in sorted(pilots, key=lambda item: item.seat)
        )
        return ExternalPilotDecisionPolicy(runtime_pilots, scenario.seed)

    def _open_game(
        self,
        client: _RawFullGameClient,
        scenario: FutureXmageScenario,
        decks: tuple[RulesDeckInput, ...],
        *,
        human_seats: Sequence[int] = (),
        decision_timeout_seconds: int | None = None,
        should_stop: Callable[[], bool] | None = None,
        free_mulligans: int | None = None,
        range_of_influence: str | None = None,
    ) -> ProviderIdentityWire:
        """Enter the lane, check the handshake, import the decks and create the game.

        ``human_seats``, ``decision_timeout_seconds``, ``free_mulligans`` and
        ``range_of_influence`` go into ``create_full_game`` only when given; ``should_stop`` is
        asked before each deck import and before the game is created and raises
        ``FullGameCancelled``."""
        norm_free, norm_roi = normalize_table_options(free_mulligans, range_of_influence)
        started = cast(StartEngineWire, client.request("start_engine"))
        if started.get("lane") != FULL_GAME_LANE:
            raise FullGameConformanceError("bridge did not enter explicit full-game lane")
        provider = cast(ProviderIdentityWire, client.request("get_provider_version"))
        capabilities = cast(CapabilitiesWire, client.request("get_capabilities"))
        self._validate_handshake(scenario, provider, capabilities)

        handles: list[str] = []
        for deck in decks:
            if should_stop is not None and should_stop():
                raise FullGameCancelled("full game cancelled before it was created")
            imported = client.request("import_deck", {"deck": self._deck_payload(deck)})
            handle = imported.get("deck_handle")
            if not isinstance(handle, dict):
                raise FullGameConformanceError("IMPORT_DECK returned no deck_handle")
            handle_id = str(handle.get("handle_id", "")).strip()
            if not handle_id:
                raise FullGameConformanceError("IMPORT_DECK returned blank handle_id")
            handles.append(handle_id)
        if should_stop is not None and should_stop():
            raise FullGameCancelled("full game cancelled before it was created")

        game_id = f"{scenario.scenario_id}:{scenario.candidate_id}:{scenario.seed}"
        player_count = scenario.player_count
        create_payload: dict[str, object] = {
            "game_id": game_id,
            "deck_handles": handles,
            "seed": scenario.seed,
            "starting_player_seat": scenario.seed % player_count,
            "starting_life": 40,
        }
        if human_seats:
            create_payload["human_seats"] = sorted({int(seat) for seat in human_seats})
        if decision_timeout_seconds is not None:
            create_payload["decision_timeout_seconds"] = int(decision_timeout_seconds)
        if norm_free is not None:
            create_payload["free_mulligans"] = norm_free
        if norm_roi is not None:
            create_payload["range_of_influence"] = norm_roi
        created = client.request("create_full_game", create_payload)
        if created.get("player_count") != player_count or created.get("seed") != scenario.seed:
            raise FullGameConformanceError(
                "full-game creation did not preserve player-count/seed contract"
            )
        if created.get("evidence_class") != FULL_GAME_EVIDENCE_CLASS:
            raise FullGameConformanceError("full-game creation returned unsafe evidence class")
        if created.get("holdout_consumed") is not False:
            raise FullGameConformanceError("technical conformance must not consume holdout")
        return provider

    def _drive(
        self,
        client: _RawFullGameClient,
        policy: FullGameDecisionPolicy,
        *,
        stop_after: int | None,
        stop_at_turn: int | None = None,
        progress: list[ProgressEntry] | None = None,
        stop: dict[str, Any] | None = None,
    ) -> tuple[int, list[str], bool]:
        """Drive authoritative decisions until terminal (or ``stop_after`` answers).

        With ``stop_at_turn`` the drive also stops before answering the first
        decision of that turn. ``progress`` collects each answered decision's
        public metadata plus the semantic response digest after acknowledged submission.

        Returns ``(decision_count, observed_decision_classes, terminal)``.
        Shared verbatim by :meth:`run` (``stop_after=None``) and
        :meth:`run_smoke` so smoke progression and full-game progression
        cannot diverge.
        """
        if self.combat_look_ahead:
            attach_look_ahead(policy, BridgeCombatProbe(client))
        status = client.request("start_full_game")
        decision_count = 0
        observed: list[str] = []
        # #818: trailing decision window for max_decisions post-mortem.
        recent: deque[_RecentDecision] = deque(maxlen=_RECENT_DECISIONS_MAXLEN)
        while True:
            failure = status.get("failure")
            if isinstance(failure, dict):
                raw_failure = json.dumps(failure, sort_keys=True)
                raise FullGameConformanceError(
                    "XMage full-game engine failed: "
                    + redacted_summary("ENGINE_FAILURE", (raw_failure,))
                )
            decision = status.get("decision")
            if isinstance(decision, dict):
                decision_class = decision.get("decision_class")
                pilot_state = decision.get("pilot_state")
                turn = pilot_state.get("turn_number") if isinstance(pilot_state, dict) else None
                if stop_at_turn is not None and type(turn) is int and turn >= stop_at_turn:
                    if stop is not None:
                        stop.update(reason="turn_boundary", turn=turn)
                    self.after_drive(client, terminal=False)
                    return decision_count, observed, False
                # Inspect the frame returned by the final permitted submission
                # before applying the cap; it may already be the turn boundary.
                if stop_after is not None and decision_count >= stop_after:
                    if stop is not None:
                        stop.update(reason="decision_limit")
                    self.after_drive(client, terminal=False)
                    return decision_count, observed, False
                decision_count += 1
                if decision_count > self.max_decisions:
                    # #818: the trailing decision window rides the architected
                    # in-memory diagnostics channel (FullGameProtocolError
                    # .diagnostics survives the public boundary; the persisted
                    # message stays redacted by design).
                    raise FullGameProtocolError(
                        f"full-game exceeded max_decisions={self.max_decisions}",
                        code="ENGINE_FAILURE",
                        diagnostics=(_summarize_recent_decisions(recent),),
                    )
                legal_options = decision.get("legal_options")
                recent.append(
                    {
                        "n": decision_count,
                        "decision_class": decision_class
                        if isinstance(decision_class, str)
                        else "?",
                        "turn": turn if type(turn) is int else None,
                        "seat": decision.get("seat") if type(decision.get("seat")) is int else None,
                        "options": len(legal_options) if isinstance(legal_options, list) else None,
                    }
                )
                if isinstance(decision_class, str) and decision_class not in observed:
                    observed.append(decision_class)
                audit = self._hidden_audit
                if audit is not None:
                    _audit_decision_frame(audit, decision, decision_count)
                response = policy.decide(decision)
                status = client.request(
                    "submit_full_game_decision",
                    {"response": response},
                )
                if progress is not None and not isinstance(status.get("failure"), dict):
                    raw_selected = response.get("selected_option_ids")
                    selected, _labels = selected_fingerprints_for_response(
                        decision,
                        [str(item) for item in raw_selected]
                        if isinstance(raw_selected, Sequence)
                        and not isinstance(raw_selected, str | bytes)
                        else [],
                    )
                    raw_ordered = response.get("ordering")
                    ordered, _ordered_labels = selected_fingerprints_for_response(
                        decision,
                        [str(item) for item in raw_ordered]
                        if isinstance(raw_ordered, Sequence)
                        and not isinstance(raw_ordered, str | bytes)
                        else [],
                    )
                    response_digest = canonical_hash(
                        {
                            "selected": selected,
                            "ordering": ordered,
                            "numeric_choice": response.get("numeric_choice"),
                            "numeric_choices": response.get("numeric_choices"),
                        }
                    )
                    seat = decision.get("seat")
                    phase = pilot_state.get("phase") if isinstance(pilot_state, dict) else None
                    progress.append(
                        (
                            str(decision_class),
                            seat if type(seat) is int else None,
                            turn if type(turn) is int else None,
                            phase if isinstance(phase, str) else None,
                            response_digest,
                            _active_seat(pilot_state),
                        )
                    )
                continue
            if bool(status.get("terminal")):
                if stop is not None:
                    stop.update(reason="terminal")
                self.after_drive(client, terminal=True)
                return decision_count, observed, True
            if stop_after is not None and decision_count >= stop_after:
                if stop is not None:
                    stop.update(reason="decision_limit")
                self.after_drive(client, terminal=False)
                return decision_count, observed, False
            status = client.request("get_full_game_decision")

    @staticmethod
    def replay_gate(
        *,
        scenario: FutureXmageScenario,
        first: FullGameConformanceResult,
        second: FullGameConformanceResult,
        tape: FullGameSemanticTapeEvidence,
    ) -> FullGameReplayGate:
        return FullGameReplayGate(
            scenario_id=scenario.scenario_id,
            seed=scenario.seed,
            semantic_replay_match=tape.passed,
            semantic_tape=tape,
            twin_transcript_hash_match=(
                first.semantic_transcript_sha256 == second.semantic_transcript_sha256
            ),
            raw_result_match=first.raw_result_sha256 == second.raw_result_sha256,
            first_semantic_sha256=first.semantic_transcript_sha256,
            second_semantic_sha256=second.semantic_transcript_sha256,
            first_raw_sha256=first.raw_result_sha256,
            second_raw_sha256=second.raw_result_sha256,
            bit_exact_replay_validated=False,
        )

    @staticmethod
    def _validate_inputs(
        scenario: FutureXmageScenario,
        decks: tuple[RulesDeckInput, ...],
        pilots: tuple[FullGamePilotBinding, ...],
    ) -> None:
        player_count = scenario.player_count
        if (
            player_count < XmageFullGameRunner.MIN_PLAYERS
            or player_count > XmageFullGameRunner.MAX_PLAYERS
        ):
            raise FullGameConformanceError("operational full-game scope is two to eight players")
        if len(decks) != player_count or len(pilots) != player_count:
            raise FullGameConformanceError(
                "deck/pilot cardinality must equal the scenario player count"
            )
        if len({deck.deck_id for deck in decks}) != player_count:
            raise FullGameConformanceError("full-game requires distinct deck identities per seat")
        if {pilot.seat for pilot in pilots} != set(range(1, player_count + 1)):
            raise FullGameConformanceError("pilot bindings must cover seats 1..N exactly")
        for index, (deck, pilot) in enumerate(
            zip(decks, sorted(pilots, key=lambda item: item.seat), strict=True),
            start=1,
        ):
            if deck.deck_id != pilot.deck_id:
                raise FullGameConformanceError(
                    f"seat {index} deck/pilot mismatch: {deck.deck_id} != {pilot.deck_id}"
                )
            if tuple(deck.commander_names) != tuple(pilot.commander_names):
                raise FullGameConformanceError(f"seat {index} commander/pilot mismatch")
            if deck.deck_hash is None:
                raise FullGameConformanceError(f"seat {index} deck_hash is required")
            XmageFullGameRunner._validate_deck_construction(deck)
        own = decks[scenario.seat - 1]
        if own.deck_id != scenario.candidate_id:
            raise FullGameConformanceError(
                "FutureXmageScenario candidate_id must occupy the declared scenario seat"
            )
        if own.deck_hash != scenario.deck_hash:
            raise FullGameConformanceError("FutureXmageScenario deck_hash does not match own deck")
        opponent_ids = tuple(
            deck.deck_id for index, deck in enumerate(decks, start=1) if index != scenario.seat
        )
        if opponent_ids != scenario.opponent_deck_ids:
            raise FullGameConformanceError(
                "FutureXmageScenario opponent_deck_ids do not match seat-ordered opponents"
            )
        own_pilot = sorted(pilots, key=lambda item: item.seat)[scenario.seat - 1]
        if own_pilot.pilot_identity != scenario.pilot_identity:
            raise FullGameConformanceError("scenario pilot_identity mismatch")
        if own_pilot.pilot_version != scenario.pilot_version:
            raise FullGameConformanceError("scenario pilot_version mismatch")
        if own_pilot.decision_policy_version != scenario.decision_policy_version:
            raise FullGameConformanceError("scenario decision_policy_version mismatch")

    @staticmethod
    def _validate_handshake(
        scenario: FutureXmageScenario,
        provider: ProviderIdentityWire,
        capabilities_payload: CapabilitiesWire,
    ) -> None:
        if provider.get("engine") != "xmage":
            raise FullGameConformanceError("full-game provider is not XMage")
        if provider.get("engine_commit") != scenario.xmage_commit:
            raise FullGameConformanceError(
                f"XMage commit mismatch: scenario={scenario.xmage_commit} "
                f"provider={provider.get('engine_commit')}"
            )
        raw_lane = capabilities_payload.get("full_game_lane")
        caps = capabilities_payload.get("capabilities")
        if not isinstance(raw_lane, dict) or not isinstance(caps, dict):
            raise FullGameConformanceError("full-game capability handshake is incomplete")
        lane = cast(FullGameLaneWire, raw_lane)
        if lane.get("lane") != FULL_GAME_LANE:
            raise FullGameConformanceError("full-game lane identity mismatch")
        if lane.get("decision_protocol_version") != FULL_GAME_DECISION_PROTOCOL_VERSION:
            raise FullGameConformanceError("full-game decision protocol mismatch")
        lane_min = lane.get("min_players")
        lane_max = lane.get("max_players")
        if (
            not isinstance(lane_min, int)
            or not isinstance(lane_max, int)
            or lane_min != XmageFullGameRunner.MIN_PLAYERS
            or lane_max not in XmageFullGameRunner.ACCEPTED_LANE_MAX_PLAYERS
            or not lane_min <= scenario.player_count <= lane_max
        ):
            raise FullGameConformanceError(
                "full-game capability player-count range does not cover the scenario"
            )
        if lane.get("evidence_class") != FULL_GAME_EVIDENCE_CLASS:
            raise FullGameConformanceError("full-game capability evidence class is unsafe")
        if lane.get("generic_capability_promotion") is not False:
            raise FullGameConformanceError("full-game lane must not promote generic capabilities")
        if lane.get("one_game_per_process") is not True:
            raise FullGameConformanceError("full-game lane must isolate one game per JVM")
        if lane.get("bit_exact_replay_validated") is not False:
            raise FullGameConformanceError("bit-exact replay may not be preclaimed")
        required_true = {
            "commander_supported",
            "partner_supported",
            "multiplayer_supported",
            "headless_supported",
            "seed_supported",
            "deck_import_supported",
            "target_selection_supported",
            "mode_selection_supported",
            "trigger_order_supported",
            "mulligan_supported",
        }
        missing = sorted(name for name in required_true if caps.get(name) is not True)
        if missing:
            raise FullGameConformanceError(
                "full-game lane missing required capabilities: " + ", ".join(missing)
            )

    @staticmethod
    def _deck_payload(deck: RulesDeckInput) -> FullGameDeckPayload:
        if deck.deck_hash is None:
            raise FullGameConformanceError(f"deck_hash required for {deck.deck_id}")
        XmageFullGameRunner._validate_deck_construction(deck)
        return {
            "deck_id": deck.deck_id,
            "deck_hash": deck.deck_hash,
            "mainboard": list(deck.mainboard),
            "commander_names": list(deck.commander_names),
            "sideboard": list(deck.sideboard),
        }

    @classmethod
    def _build_result(
        cls,
        scenario: FutureXmageScenario,
        provider: ProviderIdentityWire,
        result: FullGameResultWire,
        *,
        shutdown_disposition: str | None = None,
        hidden_audit: FullGameHiddenInformationAudit | None = None,
    ) -> FullGameConformanceResult:
        if shutdown_disposition != FULL_GAME_SHUTDOWN_GRACEFUL:
            raise FullGameConformanceError(
                f"full game shutdown not graceful: {shutdown_disposition}"
            )
        if result.get("evidence_class") != FULL_GAME_EVIDENCE_CLASS:
            raise FullGameConformanceError("result evidence class is not technical conformance")
        for field in (
            "consumed_gameplay_evidence",
            "holdout_consumed",
            "official_campaign_eligible",
        ):
            if result.get(field) is not False:
                raise FullGameConformanceError(f"unsafe full-game result flag: {field}")
        if result.get("rules_authority") != "xmage":
            raise FullGameConformanceError("result rules authority is not XMage")
        if result.get("decision_policy_authority") != "commander_lab_external_pilot":
            raise FullGameConformanceError("result decision authority is not Commander Lab pilot")
        if result.get("bit_exact_replay_validated") is not False:
            raise FullGameConformanceError("bit-exact replay was promoted without gate")
        if result.get("seed") != scenario.seed:
            raise FullGameConformanceError("result seed mismatch")
        if result.get("terminal") is not True:
            raise FullGameConformanceError("XMage full-game did not terminate")

        outcomes = result.get("outcomes")
        if not isinstance(outcomes, list) or len(outcomes) != scenario.player_count:
            raise FullGameConformanceError(
                "full-game result must contain one seat outcome per player"
            )
        winner_seats = tuple(
            int(item.get("seat", -1)) + 1
            for item in outcomes
            if isinstance(item, dict) and item.get("won") is True
        )
        semantic = cls.semantic_transcript(result)
        audit = hidden_audit or FullGameHiddenInformationAudit()
        return FullGameConformanceResult(
            scenario=scenario,
            engine_version=str(provider.get("engine_version", "unknown")),
            xmage_commit=str(provider.get("engine_commit", "")),
            decision_protocol_version=FULL_GAME_DECISION_PROTOCOL_VERSION,
            decision_count=int(cast(int, result.get("decision_count", 0))),
            terminal=True,
            winner_seats=winner_seats,
            result_payload=cast(dict[str, Any], result),
            semantic_transcript_sha256=cls._sha256(semantic),
            raw_result_sha256=cls._sha256(result),
            shutdown_disposition=FULL_GAME_SHUTDOWN_GRACEFUL,
            hidden_information_audit=audit,
            claim_basis=FullGameClaimBasis(
                hidden_information_actor_scoped=(
                    "OBSERVED" if audit.frames_audited > 0 else "DECLARED_NOT_OBSERVED"
                )
            ),
        )

    @staticmethod
    def semantic_transcript(result: FullGameResultWire) -> SemanticTranscript:
        transcript = result.get("transcript")
        semantic_events: list[SemanticEventWire] = []
        if isinstance(transcript, list):
            for raw in transcript:
                if not isinstance(raw, dict):
                    continue
                semantic_events.append(
                    {
                        "sequence": raw.get("sequence"),
                        "kind": raw.get("kind"),
                        "decision_class": raw.get("decision_class"),
                        "actor_seat": raw.get("actor_seat"),
                        "prompt": XmageFullGameRunner._semantic_text(raw.get("prompt")),
                        "selected_option_types": raw.get("selected_option_types"),
                        "selected_option_labels": XmageFullGameRunner._semantic_text_list(
                            raw.get("selected_option_labels")
                        ),
                        "numeric_choice": raw.get("numeric_choice"),
                    }
                )
        outcomes = result.get("outcomes")
        semantic_outcomes: list[SemanticOutcomeWire] = []
        if isinstance(outcomes, list):
            semantic_outcomes = [
                {
                    "seat": item.get("seat"),
                    "life": item.get("life"),
                    "won": item.get("won"),
                    "lost": item.get("lost"),
                    "left": item.get("left"),
                }
                for item in outcomes
                if isinstance(item, dict)
            ]
        return {
            "seed": result.get("seed"),
            "turn_number": result.get("turn_number"),
            "decision_count": result.get("decision_count"),
            "events": semantic_events,
            "outcomes": semantic_outcomes,
        }

    @staticmethod
    def _semantic_text(value: object) -> object:
        if not isinstance(value, str):
            return value
        text = re.sub(
            r"\s+object_id=(['\"])[^'\"]+\1",
            "",
            value,
            flags=re.IGNORECASE,
        )
        text = re.sub(
            r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
            "<engine-object>",
            text,
        )
        text = re.sub(r"(</font>)\s*\[[0-9a-fA-F]{3,8}\]", r"\1", text)
        # #710: the engine appends the short id after the object NAME, so it
        # survives whenever the message continues past it (punctuation, further
        # words, another closing tag) instead of ending the text. Strip it
        # wherever it is appended, not only before </div>/end-of-text.
        text = _XMAGE_SHORT_ID_AFTER_CLOSE_RE.sub(r"\1", text)
        text = _XMAGE_SHORT_ID_APPENDED_RE.sub("", text)
        return text

    @staticmethod
    def _semantic_text_list(value: object) -> object:
        if not isinstance(value, list):
            return value
        return [XmageFullGameRunner._semantic_text(item) for item in value]

    @staticmethod
    def _sha256(value: SemanticTranscript | FullGameResultWire) -> str:
        payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(payload.encode()).hexdigest()


def full_game_protocol_id(scenario: FutureXmageScenario) -> str:
    """The ``game_id`` the bridge knows a game of ``scenario`` by (``create_full_game``)."""
    return f"{scenario.scenario_id}:{scenario.candidate_id}:{scenario.seed}"


@dataclass(frozen=True)
class FullGameEventPage:
    """Public engine events after an offset, and the offset after the last of them."""

    events: tuple[object, ...]
    latest_offset: int


class FullGameMatch:
    """One created game in a :class:`FullGameBridgeSession`: the public steps of its protocol.

    ``drive`` lets the pilots answer every decision (the runner's own loop); ``start``,
    ``next_decision`` and ``answer`` let a caller answer decisions itself, one at a time. A game
    is played one way: ``drive`` after ``start`` (or ``start`` twice) is refused, because both
    send ``start_full_game``. The engine decides every rule; these steps only carry questions
    and answers. Every decision frame either way passes the actor-scoped hidden-information
    audit into :attr:`hidden_audit`; a leaking frame raises ``FullGameConformanceError``.
    """

    def __init__(
        self,
        session: FullGameBridgeSession,
        scenario: FutureXmageScenario,
        policy: FullGameDecisionPolicy,
        provider: ProviderIdentityWire,
    ) -> None:
        self._session = session
        self.scenario = scenario
        self.policy = policy
        self.provider = provider
        self.game_id = full_game_protocol_id(scenario)
        self.hidden_audit = FullGameHiddenInformationAudit()
        self._started = False
        self._frames_seen = 0
        self._counted_decisions: set[str] = set()

    def drive(
        self,
        *,
        stop_after: int | None = None,
        stop_at_turn: int | None = None,
        progress: list[ProgressEntry] | None = None,
        stop: dict[str, object] | None = None,
    ) -> tuple[int, list[str], bool]:
        """Let the pilots answer until terminal; ``(decision_count, decision_classes, terminal)``.

        Every decision frame is checked for actor-scoped hidden information on the way
        (:attr:`hidden_audit`), as in :meth:`XmageFullGameRunner.run`.
        """
        self._mark_started()
        runner = self._session.runner
        runner._hidden_audit = self.hidden_audit
        try:
            return runner._drive(
                self._session.client,
                self.policy,
                stop_after=stop_after,
                stop_at_turn=stop_at_turn,
                progress=progress,
                stop=stop,
            )
        finally:
            runner._hidden_audit = None

    def _mark_started(self) -> None:
        if self._started:
            raise FullGameConformanceError("full game already started in this match")
        self._started = True

    def _request(
        self, message_type: str, payload: dict[str, object] | None = None
    ) -> dict[str, object]:
        return self._session.client.request(message_type, payload)

    def _audited(
        self, status: dict[str, object], *, raise_on_failure: bool = True
    ) -> dict[str, object]:
        """The status after the checks of the runner's drive loop: an engine failure raises
        (redacted, as in ``drive``); a decision frame is audited every time it is delivered and
        counted once per ``decision_id`` (reading the same open decision again adds nothing).

        With ``raise_on_failure`` false a failure status is handed back for the caller's own
        failure handling (PLAY); the audit of a decision frame applies either way."""
        failure = status.get("failure")
        if raise_on_failure and isinstance(failure, dict):
            raw_failure = json.dumps(failure, sort_keys=True)
            raise FullGameConformanceError(
                "XMage full-game engine failed: "
                + redacted_summary("ENGINE_FAILURE", (raw_failure,))
            )
        decision = status.get("decision")
        if isinstance(decision, dict):
            decision_id = decision.get("decision_id")
            new = not (isinstance(decision_id, str) and decision_id in self._counted_decisions)
            if new:
                self._frames_seen += 1
            _audit_decision_frame(self.hidden_audit, decision, self._frames_seen, count=new)
            if new and isinstance(decision_id, str):
                self._counted_decisions.add(decision_id)
        return status

    def start(self, *, raise_on_failure: bool = True) -> dict[str, object]:
        """Start play; the status with the first open decision (or terminal), audited."""
        self._mark_started()
        return self._audited(self._request("start_full_game"), raise_on_failure=raise_on_failure)

    def next_decision(self, *, raise_on_failure: bool = True) -> dict[str, object]:
        """The current status: the open decision (audited), terminal or failure."""
        return self._audited(
            self._request("get_full_game_decision"), raise_on_failure=raise_on_failure
        )

    def answer(
        self, response: dict[str, object], *, raise_on_failure: bool = True
    ) -> dict[str, object]:
        """Submit the answer to the open decision; the status after it, audited."""
        return self._audited(
            self._request("submit_full_game_decision", {"response": response}),
            raise_on_failure=raise_on_failure,
        )

    def events(self, offset: int = 0) -> FullGameEventPage:
        """The engine's public event log after its first ``offset`` events.

        The engine cuts the log (``after_offset``) and refuses an offset past its end
        (``INVALID_EVENT_OFFSET``); a missing or malformed answer is an error, never an empty
        page. Not the qualification harness's ``client.events(offset)`` of the mid-game lane,
        which reads another bridge.
        """
        if type(offset) is not int or offset < 0:
            raise ValueError("offset must be a non-negative integer")
        raw = self._request("export_event_log", {"after_offset": offset})
        events = raw.get("events")
        latest = raw.get("latest_offset")
        if not isinstance(events, list) or type(latest) is not int:
            raise FullGameProtocolError(
                "export_event_log returned no event list", code="INVALID_RESPONSE"
            )
        if latest < offset or len(events) != latest - offset:
            raise FullGameProtocolError(
                "export_event_log does not match the requested offset", code="INVALID_RESPONSE"
            )
        return FullGameEventPage(events=tuple(events), latest_offset=latest)

    def concede_offer(self, player_id: str) -> dict[str, object]:
        """Whether the engine lets ``player_id`` concede now."""
        return self._request("get_concede_offer", {"player_id": player_id})

    def concede(self, player_id: str, *, raise_on_failure: bool = True) -> dict[str, object]:
        """Concede for ``player_id``; the status after it (the next open decision), audited."""
        return self._audited(
            self._request(
                "submit_concede", {"proposal": {"actor_id": player_id, "player_id": player_id}}
            ),
            raise_on_failure=raise_on_failure,
        )

    def result(self) -> FullGameResultWire:
        """The engine's raw result of the finished game."""
        return cast(FullGameResultWire, self._request("get_full_game_result"))

    def shutdown(self) -> object:
        """End this game in the bridge (the process stays); the raw acknowledgement."""
        return self._request("shutdown_game")

    def conformance_result(self, result: FullGameResultWire) -> FullGameConformanceResult:
        """The checked result of this game, resting on how its session's process ended (read
        from the session, not from the caller) and carrying this match's audit. Before the
        session is closed there is no disposition, so this raises."""
        return self._session.runner.conformance_result(
            self.scenario,
            self.provider,
            result,
            shutdown_disposition=self._session.shutdown_disposition,
            hidden_audit=self.hidden_audit,
        )


class FullGameBridgeSession:
    """One bridge process of a runner: open it, create games in it, close it.

    The process is configured from the runner (command, working directory, timeouts, private
    card repository). It speaks to one caller thread at a time.
    """

    def __init__(
        self,
        runner: XmageFullGameRunner,
        *,
        client_factory: Callable[..., FullGameBridgeClient] | None = None,
    ) -> None:
        command = runner.command
        self.runner = runner
        if client_factory is not None:
            self.client = client_factory(
                command,
                cwd=runner.cwd,
                request_timeout_seconds=runner.request_timeout_seconds,
                private_card_repository=runner.private_card_repository,
                shutdown_grace_seconds=runner.shutdown_grace_seconds,
            )
        elif command is None:
            raise FullGameConformanceError("full-game bridge is not configured")
        else:
            # looked up at call time, so a test double of the module's client takes effect
            self.client = _RawFullGameClient(
                command,
                cwd=runner.cwd,
                request_timeout_seconds=runner.request_timeout_seconds,
                private_card_repository=runner.private_card_repository,
                shutdown_grace_seconds=runner.shutdown_grace_seconds,
            )

    @property
    def shutdown_disposition(self) -> str | None:
        """How the process ended (``graceful_shutdown``, ``forced_kill``, ...); ``None`` while
        it runs."""
        return self.client.shutdown_disposition

    @property
    def transport_failure(self) -> str | None:
        """The code that made the channel unusable (timeout, broken pipe, ...), or ``None``."""
        return self.client.transport_failure

    def bridge_gone(self) -> bool:
        """True when the channel is unusable or the started process has exited."""
        return self.client.transport_failure is not None or self.client.process_exited()

    def kill(self) -> None:
        """Kill the process at once (a caller stuck in a request on another thread then fails
        and closes the session)."""
        self.client.kill()

    def start(self) -> None:
        """Start the bridge process."""
        self.client.start()

    def create_game(
        self,
        scenario: FutureXmageScenario,
        decks: tuple[RulesDeckInput, ...],
        policy: FullGameDecisionPolicy,
        *,
        human_seats: Sequence[int] = (),
        decision_timeout_seconds: int | None = None,
        should_stop: Callable[[], bool] | None = None,
        free_mulligans: int | None = None,
        range_of_influence: str | None = None,
    ) -> FullGameMatch:
        """Enter the full-game lane, check the handshake, import the decks and create the game
        of ``scenario`` (``policy`` from :meth:`XmageFullGameRunner.decision_policy`).

        ``human_seats``: seats whose decisions come from outside (the engine waits for them,
        ``decision_timeout_seconds`` long, 0 = unlimited); ``free_mulligans`` and
        ``range_of_influence`` override XMage's Commander table defaults; all are sent only
        when given. ``should_stop`` is asked between the deck imports; ``True`` raises
        ``FullGameCancelled`` before the game exists."""
        norm_free, norm_roi = normalize_table_options(free_mulligans, range_of_influence)
        _note_free_mulligans(policy, norm_free)
        if norm_free is not None or norm_roi is not None:
            provider = self.runner._open_game(
                self.client,
                scenario,
                decks,
                human_seats=human_seats,
                decision_timeout_seconds=decision_timeout_seconds,
                should_stop=should_stop,
                free_mulligans=norm_free,
                range_of_influence=norm_roi,
            )
        elif human_seats or decision_timeout_seconds is not None or should_stop is not None:
            provider = self.runner._open_game(
                self.client,
                scenario,
                decks,
                human_seats=human_seats,
                decision_timeout_seconds=decision_timeout_seconds,
                should_stop=should_stop,
            )
        else:
            # without options the hook is called as before (a runner hook with the old
            # signature, e.g. a test double, keeps working)
            provider = self.runner._open_game(self.client, scenario, decks)
        if self.runner.combat_look_ahead:
            attach_look_ahead(policy, BridgeCombatProbe(self.client))
        return FullGameMatch(self, scenario, policy, provider)

    def close(self) -> str:
        """End the process and return its observed disposition."""
        disposition = self.client.close()
        self.client.shutdown_disposition = disposition
        return disposition

    def __enter__(self) -> FullGameBridgeSession:
        self.start()
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


__all__ = [
    "CARD_REPOSITORY_WARMUP_TIMEOUT_SECONDS",
    "COLD_START_RETRY_ATTEMPTS",
    "COLD_START_RETRY_BACKOFF_SECONDS",
    "FULL_GAME_DECISION_PROTOCOL_VERSION",
    "FULL_GAME_EVIDENCE_CLASS",
    "FULL_GAME_LANE",
    "FULL_GAME_SHUTDOWN_ALREADY_EXITED",
    "FULL_GAME_SHUTDOWN_FORCED_KILL",
    "FULL_GAME_SHUTDOWN_GRACEFUL",
    "FULL_GAME_SHUTDOWN_UNACKED_EXIT",
    "FULL_GAME_STARTUP_ATTEMPTS",
    "FULL_GAME_STARTUP_BACKOFF_SECONDS",
    "MAX_FREE_MULLIGANS",
    "TACTICAL_PROBE_FLAG",
    "TACTICAL_PROBE_PROPERTY",
    "VALID_RANGE_OF_INFLUENCE",
    "XMAGE_FULL_GAME_COMMAND_ENV",
    "ExternalPilotDecisionPolicy",
    "FullGameBridgeClient",
    "FullGameBridgeSession",
    "FullGameCancelled",
    "FullGameConformanceError",
    "FullGameConformanceResult",
    "FullGameDecisionPolicy",
    "FullGameEventPage",
    "FullGameMatch",
    "FullGamePilotBinding",
    "FullGameProtocolError",
    "FullGameReplayGate",
    "FullGameSemanticTapeEvidence",
    "ProgressEntry",
    "XmageFullGameRunner",
    "_RuntimePilot",
    "ensure_shared_card_repository",
    "full_game_protocol_id",
    "is_cold_start_timeout",
    "is_startup_collision",
    "mana_payment_fit",
    "normalize_table_options",
    "public_error",
    "public_full_game_errors",
    "tactical_probe_setting",
    "validate_deck_construction",
]
